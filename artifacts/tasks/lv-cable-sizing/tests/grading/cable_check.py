#!/usr/bin/env python3
"""electrical / lv_cable_sizing - the constraint families.

Feasibility families are decided on the grader's OWN recomputation from the candidate's
selections (size, material, sets, duct assignment), never on the candidate's declared numbers.
Method families are decided on the declared numbers, because that is what shows the right rule
was applied.  Both directions are needed: a schedule can be feasible by luck and a declaration
can be right while the selection is not.
"""
from __future__ import annotations

import math

import evaluate as E
import nm_model as M
import parse as P
import rules as R

TOL_LEN = 0.03
TOL_A = 0.05
TOL_DECL = 0.02
TOL_PCT = 0.20      # percentage points
TOL_COST = 0.015     # a 32-circuit ledger assembled by hand is right to a rounding
TOL_SPLIT = 0.02     # material and labour content of that ledger
TOL_SPLIT_SUM = 0.005


def _rel(a, b) -> float:
    if a is None or b is None:
        return 9e9
    if abs(b) < 1e-9:
        return abs(a - b)
    return abs(a - b) / abs(b)


def choices_from(sched: dict, book: dict, truth: dict) -> dict:
    """Reconstruct the candidate's selections.  Duct assignment may be given either in the
    schedule row or in the calculation book; both are accepted."""
    book_ducts = P.get(book or {}, "duct_assignment", "ductassignments", "ducts",
                       default={}) or {}
    out = {}
    for tag, r in sched.items():
        if tag not in truth["circuits"]:
            continue
        size = P.norm_size(r.get("size"))
        mat = P.norm_material(r.get("material"))
        sets = P.num(r.get("sets"), 1)
        egc = P.norm_size(r.get("egc"))
        ducts = P.norm_duct(r.get("ducts"))
        n_sets = max(1, int(round(sets or 1)))
        if len(ducts) != n_sets:              # "D4 - D8": a range, or two ducts joined by a dash
            alt = P.norm_duct(r.get("ducts"), expand_ranges=False)
            if len(alt) == n_sets:
                ducts = alt
        if not ducts and isinstance(book_ducts, dict):
            for k, v in book_ducts.items():
                if P.norm_tag(k) == tag:
                    ducts = P.norm_duct(v)
                    break
        if size is None or mat is None:
            continue
        out[tag] = {"size": size, "material": mat, "sets": max(1, int(round(sets or 1))),
                    "ducts": ducts, "egc": egc or R.egc_base(truth["circuits"][tag]["ocpd_a"])}
    return out


def min_size_for_vd(tag: str, choices: dict, truth: dict, reading: str = "ampacity") -> str:
    """The smallest size ADMISSIBLE ON THIS CIRCUIT that still satisfies ampacity - the size
    the conductor would have been if voltage drop had not driven it up, which is what triggers
    the equipment grounding conductor increase.

    It must respect every selection rule the grader itself enforces (material minimum, the
    equipment's largest accepted conductor, the number of sets), or it returns a size the same
    grader would reject and then charges the candidate for an upsize it never made."""
    c = truth["circuits"][tag]
    ch = dict(choices[tag])
    need = R.i_ampacity(c, truth["equipment"], None)
    for s in M.SIZES:
        if not admissible(tag, s, ch["material"], int(ch["sets"]), truth):
            continue
        trial = {k: dict(v) for k, v in choices.items()}
        trial[tag]["size"] = s
        rise = {}
        for bank in truth["banks"]:
            rise.update(E.duct_thermal(trial, truth, bank))
        try:
            a = E.corrected_ampacity(tag, trial, truth, rise)
        except Exception:  # noqa: BLE001
            continue
        if a[reading] * int(ch["sets"]) >= need - 1e-6:
            return s
    return ch["size"]


MAX_SETS = 6          # EDS-26 3.4.4


def admissible(tag: str, size: str, material: str, sets: int, truth: dict) -> bool:
    """Every selection rule of the project, in one place."""
    c = truth["circuits"][tag]
    if not R.min_size_ok(size, material):
        return False
    if sets < 1 or sets > MAX_SETS:
        return False
    if c["phases"] == 1 and sets > 1:
        return False
    if sets > 1 and M.awg_cmil(size) < M.awg_cmil("1/0") - 1e-6:     # EDS-26 3.4.4
        return False
    for t in (c["from"], c["to"]):
        e = truth["equipment"].get(t)
        if not e:
            continue
        if M.awg_cmil(size) > M.awg_cmil(e["max_lug_size"]) + 1e-6:
            return False
        if sets > e["max_sets"]:
            return False
    if c["install"].startswith("DUCT"):
        b = truth["banks"][c["install"].split(":")[1]]
        if sets > len(b["available"]):
            return False
        # three phase conductors and an equipment grounding conductor in one duct, at the
        # project's 40 percent fill limit (EDS-26 6.1, applied to a duct as to a raceway)
        area = (c["phases"] + 1) * math.pi / 4 * M.cable_od_in(M.awg_cmil(size)) ** 2
        if area > 0.40 * math.pi / 4 * b["duct_id_in"] ** 2:
            return False
    return True


def check(sched: dict, book: dict, truth: dict, dxf_facts: dict) -> dict:
    """-> {rows: {tag: {family: bool}}, package: {family: bool}, cost, notes}"""
    notes = []
    choices = choices_from(sched, book, truth)
    res = E.evaluate(choices, truth) if choices else {"rows": {}, "cost": None, "duct_rise": {}}
    rows = {}
    used_sizes = set()
    for tag, c in truth["circuits"].items():
        f = {k: False for k in ROW_FAMILIES}
        r = sched.get(tag)
        ch = choices.get(tag)
        present = bool(r) and bool(ch)
        if not present:
            rows[tag] = {"P": False, "families": f}
            continue
        ev = res["rows"][tag]
        det = ev["detail"]
        need = ev["required_a"]
        cm = M.awg_cmil(ch["size"])
        used_sizes.add(ch["size"])

        # --- F01 route length
        f["F01"] = _rel(P.num(r.get("length")), c["length_ft"]) <= TOL_LEN
        # --- F02 ampacity adequate (grader recomputation)
        f["F02"] = bool(ev["ampacity_ok"])
        # --- F03 the design current the row was sized to
        # The brief defines design_current_a as "the current the
        # conductor's corrected ampacity had to carry" and corrected_ampacity_a as PER SET, so on
        # a parallel-set circuit the per-set share is a faithful reading of the column.  Read
        # whichever the row meant, as F04 already does for the ampacity column.
        d_cur = P.num(r.get("design_current"))
        f["F03"] = bool(d_cur is not None and (
            _rel(d_cur, need) <= TOL_DECL or _rel(d_cur * ch["sets"], need) <= TOL_DECL))
        # --- F04 termination temperature column applied
        # the schedule may tabulate the ampacity per set or the total of the sets; read
        # whichever the row meant, then hold that reading to the termination limit
        decl_amp = P.num(r.get("corrected_ampacity"))
        cap = det.get("termination_cap")
        cands = [decl_amp, (decl_amp / ch["sets"]) if decl_amp else None]
        cands = [x for x in cands if x is not None]
        per_set = (min(cands, key=lambda x: _rel(x, ev["ampacity_per_set"])) if cands else None)
        f["F04"] = bool(cap is not None and per_set is not None
                        and per_set <= cap * (1 + TOL_A))
        # --- F05/F06/F07 the ampacity method of the installation class
        meth_ok = (decl_amp is not None
                   and min(_rel(decl_amp, ev["ampacity_per_set"]),
                           _rel(decl_amp, ev["ampacity_total"])) <= TOL_A)
        inst = c["install"]
        f["F05"] = meth_ok if inst.startswith("DUCT") else True
        f["F06"] = meth_ok if inst == "TRAY" else True
        f["F07"] = meth_ok if inst == "RACEWAY" else True
        # --- F08 the circuit's own voltage-drop limit
        if c["cls"] == "FIREPUMP":
            f["F08"] = True
        elif c["cls"] in R.FEEDER_CLASSES:
            f["F08"] = ev["feeder_cum_pct"] <= truth["limits"]["vd_feeder"] + R.VD_TOL_PCT
        else:
            f["F08"] = ev["vd_pct"] <= truth["limits"]["vd_branch"] + R.VD_TOL_PCT
        # --- F09 cumulative voltage drop at the load
        f["F09"] = (True if c["cls"] == "FIREPUMP"
                    else ev["total_cum_pct"] <= truth["limits"]["vd_total"] + R.VD_TOL_PCT)
        # --- F10 the load assumed for voltage drop.  For the SERVICE class the corpus
        # accepts either the service device rating or the ampacity the service conductors are
        # sized to (EDS-26 2.3), so both readings pass.
        wants = [R.i_voltage_drop(c, truth["equipment"])]
        if c["cls"] == "SERVICE":
            wants.append(float(truth["equipment"][c["to"]]["bus_a"]))
        f["F10"] = any(_rel(P.num(r.get("vd_load")), w) <= TOL_DECL for w in wants)
        # --- F11 fire pump
        if c["cls"] == "FIREPUMP":
            start = ev["feeder_cum_pct"] + ev["vd_pct"] * (c["lrc_a"] / max(1e-9,
                                                                           c["connected_a"]))
            f["F11"] = (ev["total_cum_pct"] <= truth["limits"]["fire_pump_run"] + R.VD_TOL_PCT
                        and start <= truth["limits"]["fire_pump_start"] + R.VD_TOL_PCT)
        else:
            f["F11"] = True
        # --- F12 material rules
        f["F12"] = R.min_size_ok(ch["size"], ch["material"])
        # --- F13 minimum size and device
        f["F13"] = cm >= M.awg_cmil("12") - 1e-6 and (
            c["ocpd_a"] >= 20 or c["cls"] in R.FEEDER_CLASSES)
        # --- F14 terminations, parallel sets and physical fit
        f["F14"] = admissible(tag, ch["size"], ch["material"], ch["sets"], truth)
        # --- F15 equipment grounding conductor
        # the ampacity-only size depends on which reading of the tables the engineer used;
        # the grounding conductor is adequate if it is adequate under either
        wants = [R.egc_required(c["ocpd_a"], ch["size"], min_size_for_vd(tag, choices, truth, rd))
                 for rd in ("ampacity", "ampacity_published")]
        want = min(wants, key=M.awg_cmil)
        f["F15"] = (M.awg_cmil(ch["egc"]) >= M.awg_cmil(want) - 1e-6) if ch["egc"] else False
        # --- F16 raceway fill and jam ratio
        if inst == "RACEWAY":
            want_trade = R.conduit_for(R.n_conductors(c), M.cable_od_in(cm),
                                       M.cable_od_in(M.awg_cmil(ch["egc"])), ch["size"])
            got = P.num(r.get("raceway_trade"))
            # trade sizes are labels, not measurements: 1.2 means the 1-1/4 inch trade size
            snapped = min(R.TRADE_SIZES, key=lambda t: abs(t - got)) if got is not None else None
            near = snapped is not None and abs(snapped - got) <= 0.10 * snapped
            f["F16"] = bool(near and snapped >= want_trade - 1e-9
                            and not (c["phases"] == 3
                                     and 2.8 <= R.CONDUIT_ID[snapped] / M.cable_od_in(cm) <= 3.2))
        else:
            f["F16"] = True
        # --- S01 row completeness
        f["S01"] = all(r.get(k) not in (None, "") for k in
                       ("install", "length", "sets", "size", "material", "egc",
                        "design_current", "corrected_ampacity", "vd_pct", "cum_vd_pct"))
        # --- S04 ambient and current-carrying conductors indicated
        amb = P.num(r.get("ambient"))
        want_amb = (truth["tray"]["ambient_c"] if inst == "TRAY"
                    else truth["site"]["earth_ambient_c"] if inst.startswith("DUCT")
                    else max(float(c["ambient_c"]), R.MIN_AMBIENT_C))
        f["S04"] = (amb is not None and abs(amb - want_amb) <= 1.5
                    and P.num(r.get("ccc")) is not None)
        # --- S05 governing constraint named, and it is the one that actually binds
        f["S05"] = _governing_ok(r.get("governing"), tag, ev, c, truth, det)
        rows[tag] = {"P": True, "families": f, "vd": ev["vd_pct"],
                     "cum": ev["total_cum_pct"], "ampacity": ev["ampacity_total"]}

    pkg = {}
    # --- F17 duct assignment
    pkg["F17"] = _duct_ok(choices, truth)
    # --- F18 tray fill
    sum_od = sum(truth["circuits"][t]["phases"] * int(choices[t]["sets"])
                 * M.cable_od_in(M.awg_cmil(choices[t]["size"]))
                 for t in truth["tray"]["circuits"] if t in choices)
    pkg["F18"] = sum_od <= truth["tray"]["fill_limit"] * truth["tray"]["width_in"] + 1e-9
    # --- F19 size standardisation
    big = {s for s in used_sizes if M.awg_cmil(s) > M.awg_cmil("1") + 1e-6}
    pkg["F19"] = len(big) <= truth["limits"]["sku_cap"]
    # --- F20 service entrance sized to the main bus
    se = sched.get("SE-1")
    bus = float(truth["equipment"]["MSB-1"]["bus_a"])
    se_cur = P.num(se.get("design_current")) if se else None
    se_sets = max(1, int(P.num(se.get("sets")) or 1)) if se else 1
    # per-set or total, as F03
    pkg["F20"] = bool(se and se_cur is not None
                      and (_rel(se_cur, bus) <= TOL_DECL or _rel(se_cur * se_sets, bus) <= TOL_DECL)
                      and rows.get("SE-1", {}).get("families", {}).get("F02"))
    # --- F21 declared cost ledger matches the recomputation
    cost = res["cost"]
    decl = P.num(P.get(book or {}, "total_usd", "total", "installed_cost_usd", "package_total"))
    pkg["F21"] = bool(cost and decl is not None and _rel(decl, cost["total_usd"]) <= TOL_COST)
    # Where the ledger declares its material and labour content, the two must add up to
    # the declared total and each must reproduce the recomputation.  A ledger that declares
    # neither is decided on the total alone - the split is documentation (S02, D3), and only a
    # WRONG ledger is a hard fault.
    led = (book or {}).get("cost") if isinstance((book or {}).get("cost"), dict) else {}
    d_mat = P.num(P.get(led, "material_usd", "materials_usd", "material"))
    d_lab = P.num(P.get(led, "labor_usd", "labour_usd", "labor", "labour"))
    if pkg["F21"] and (d_mat is not None or d_lab is not None) and "labor_usd" in cost:
        pkg["F21"] = bool(d_mat is not None and d_lab is not None
                          and _rel(d_mat + d_lab, decl) <= TOL_SPLIT_SUM
                          and _rel(d_mat, cost["material_usd"]) <= TOL_SPLIT
                          and _rel(d_lab, cost["labor_usd"]) <= TOL_SPLIT)
        if not pkg["F21"]:
            notes.append("cost ledger: material / labour do not reproduce the package")
    # --- F22 no superseded criterion governs
    pkg["F22"] = _no_superseded(book, truth, notes)
    # --- S02 calculation book completeness
    pkg["S02"] = _book_complete(book, truth)
    # --- S03 the contract sheet
    pkg["S03"] = bool(dxf_facts.get("ok"))
    return {"rows": rows, "package": pkg, "cost": cost, "notes": notes,
            "choices": choices, "sum_od_in": round(sum_od, 3),
            "distinct_sizes_over_1awg": sorted(big, key=M.SIZES.index)}


def _governing_ok(text, tag, ev, c, truth, det) -> bool:
    """The row must name a requirement that could actually have decided this conductor.

    It must not invent one: naming voltage drop on a circuit with a percentage point and a half
    of budget left is a claim the design does not support.  Beyond that the check is
    deliberately permissive, because more than one requirement can be binding at once."""
    s = P.norm_key(text)
    if not s:
        return False
    if c["cls"] in R.FEEDER_CLASSES:
        vd_slack = truth["limits"]["vd_feeder"] - ev["feeder_cum_pct"]
    else:
        vd_slack = truth["limits"]["vd_branch"] - ev["vd_pct"]
    names_vd = any(k in s for k in ("voltagedrop", "vd", "voltage", "drop"))
    names_other = any(k in s for k in (
        "ampacity", "thermal", "ampac", "current", "neher", "mcgrath", "load", "bus", "mutual",
        "solar", "termination", "lug", "termina", "minimum", "material", "copper", "alumin",
        "fill", "jam", "duct", "tray", "standard", "size", "grounding", "spare", "device",
        "breaker", "rating", "125", "correction", "adjust", "ambient", "grouping"))
    if names_vd and not names_other and vd_slack > 1.5:
        return False                      # a voltage-drop claim the design does not support
    return names_vd or names_other


def _duct_ok(choices: dict, truth: dict) -> bool:
    used = {}
    for tag, c in truth["circuits"].items():
        if not c["install"].startswith("DUCT"):
            continue
        ch = choices.get(tag)
        if not ch:
            return False
        b = truth["banks"][c["install"].split(":")[1]]
        ds = ch["ducts"][: int(ch["sets"])]
        if len(set(ds)) != int(ch["sets"]):
            return False
        for d in ds:
            if d not in b["available"] or d in used:
                return False
            used[d] = tag
    return True


SUPERSEDED_MARKERS = {"termination_allowance_ft": (5.0, R.TERMINATION_ALLOWANCE_FT),
                      "load_factor": (None, 1.0)}


def _no_superseded(book, truth, notes) -> bool:
    """The superseded EDS Rev 2 values must not appear as governing parameters."""
    if not book:
        return False
    ok = True
    ta = P.num(P.get(book, "termination_allowance_ft", "termination_allowance"))
    if ta is not None and abs(ta - 5.0) < 0.51:
        ok = False
        notes.append("termination allowance is the superseded Rev 2 value")
    ea = P.num(P.get(book, "earth_ambient_c", "earth_ambient", "ta_earth_c"))
    if ea is not None and abs(ea - 20.0) < 0.51:
        ok = False
        notes.append("earth ambient is the superseded Rev 2 value")
    lf = P.num(P.get(book, "load_factor", "loadfactor"))
    if lf is not None and lf < 0.95:
        ok = False
        notes.append("load factor below the 100 percent required for the duct banks")
    # The front sheet may honestly file the NATIVE-soil value under a "soil" name
    # and the thermal backfill, which the design is computed on, in a row of its own.  The
    # fault is a book that carries the native value and NOWHERE the backfill value.
    rhos = [P.num(v) for k, v in book.items()
            if "resistiv" in P.norm_key(k) and not any(w in P.norm_key(k) for w in
                                                       ("encas", "concrete", "insul", "duct",
                                                        "pvc"))]
    rhos = [x for x in rhos if x is not None]
    has_native = any(abs(x - truth["site"]["rho_soil_native_k_m_w"]) < 0.02 for x in rhos)
    has_backfill = any(abs(x - truth["site"]["rho_backfill_k_m_w"]) < 0.031 for x in rhos)
    if has_native and not has_backfill:
        ok = False
        notes.append("native-soil resistivity used where the trench is thermal backfill")
    return ok


BOOK_KEYS = [("outdoor_design_dry_bulb_c", "outdoor_design_c", "outdoor_design"),
             ("roof_ambient_c", "roof_ambient"),
             ("earth_ambient_c", "earth_ambient"),
             ("soil_thermal_resistivity_k_m_w", "rho_soil", "earth_thermal_resistivity"),
             ("encasement_thermal_resistivity_k_m_w", "rho_concrete"),
             ("solar_irradiance_w_m2", "solar"),
             ("load_factor",),
             ("termination_allowance_ft", "termination_allowance",
              "termination_allowance_per_end_ft"),
             ("vd_start_point", "voltage_drop_start_point", "start_point",
              "calculation_start_point"),
             ("duct_assignment", "ducts", "duct_assignments", "duct_plan"),
             ("total_usd", "total", "installed_cost_usd", "package_total_usd",
              "total_installed_cost_usd"),
             ("ampacity_basis", "basis_of_ampacities", "ampacity_method", "ampacity_basis_method")]


def _book_complete(book, truth) -> bool:
    """S02: the calculation front sheet is the workbook the instruction specifies, carries
    every parameter, and its ledger shows the material and the labour content."""
    if not book or book.get("_format") != "xlsx":
        return False
    if not all(P.get(book, *names) not in (None, "") for names in BOOK_KEYS):
        return False
    led = book.get("cost") if isinstance(book.get("cost"), dict) else {}
    return led.get("material_usd") is not None and led.get("labor_usd") is not None


ROW_FAMILIES = ("F01", "F02", "F03", "F04", "F05", "F06", "F07", "F08", "F09", "F10", "F11",
                "F12", "F13", "F14", "F15", "F16", "S01", "S04", "S05")
PKG_FAMILIES = ("F17", "F18", "F19", "F20", "F21", "F22", "S02", "S03")   # F23: basis_check
