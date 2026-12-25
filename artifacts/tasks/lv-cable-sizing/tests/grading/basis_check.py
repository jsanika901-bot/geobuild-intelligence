#!/usr/bin/env python3
"""Design-basis families D1-D4: everything in the basis that reduces to a checkable fact is a
PROGRAM check, and only the residual goes to judge.py.

The basis carries a fenced ```json block; D1-D4 are decided on that block against the pristine
truth, with the narrative required only for the judged items.
"""
from __future__ import annotations

import json
import re

import parse as P
import rules as R

TOL = 0.03


def extract_block(md: str) -> tuple:
    if not md:
        return None, "design_basis.md missing"
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", md, re.S)
    if not m:
        m = re.search(r"(\{.*\})", md, re.S)
    if not m:
        return None, "no json block in design_basis.md"
    try:
        return json.loads(m.group(1)), ""
    except Exception as e:  # noqa: BLE001
        return None, f"basis json unparseable: {type(e).__name__}"


def _close(a, b, tol=TOL) -> bool:
    a, b = P.num(a), P.num(b)
    if a is None or b is None:
        return False
    return abs(a - b) <= max(tol * abs(b), 1e-9)


def check_d1(basis, truth) -> bool:
    """The environmental parameters, each with the document it came from."""
    if not basis:
        return False
    env = P.get(basis, "environment", "environmental_parameters", "parameters", default=basis)
    s = truth["site"]
    ok = (_close(P.get(env, "outdoor_design_dry_bulb_c", "outdoor_design_c"),
                 s["outdoor_design_c"], 0.02)
          and _close(P.get(env, "roof_ambient_c", "roof_ambient"), truth["tray"]["ambient_c"],
                     0.02)
          and _close(P.get(env, "earth_ambient_c", "earth_ambient"), s["earth_ambient_c"], 0.03)
          and _close(P.get(env, "soil_thermal_resistivity_k_m_w", "rho_soil",
                           "earth_thermal_resistivity"), s["rho_backfill_k_m_w"], 0.05)
          and _close(P.get(env, "solar_irradiance_w_m2", "solar"), s["solar_w_m2"], 0.02))
    src = json.dumps(P.get(basis, "sources", "source", default={}) or {}).lower() + \
        json.dumps(env).lower()
    named = sum(k in src for k in ("noaa", "normals", "geo-4210", "geo 4210", "m-501", "m 501",
                                   "usw00003145", "station"))
    return bool(ok and named >= 2)


_TAG = re.compile(r"\b[A-Z]{1,4}\s*-\s*\d{1,3}[A-Z]?\b")


def _chain_value(v):
    """The feeder-chain percentage, from a number, a string, or one value per chain.

    Circuit tags are removed before
    numbers are read, a value after the last "=" is the total, and members whose key says
    "limit", "allow" or "budget" are not part of what was SPENT."""
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dict):
        vals = [_chain_value(x) for k, x in v.items()
                if not any(w in str(k).lower() for w in ("limit", "allow", "budget", "max"))]
        vals = [x for x in vals if x is not None]
        return max(vals) if vals else None
    if isinstance(v, (list, tuple)):
        vals = [x for x in (_chain_value(i) for i in v) if x is not None]
        return max(vals) if vals else None
    s = _TAG.sub(" ", str(v).upper())
    if "=" in s:
        s = s.rsplit("=", 1)[1]
        n = re.search(r"\d+(?:\.\d+)?", s)
        return float(n.group(0)) if n else None
    nums = [float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", s)]
    return max(nums) if nums else None


def check_d2(basis, truth) -> tuple:
    """The voltage-drop budget: the start point, the non-reset at the 208 V transformer, and
    the feeder-chain total the design actually spends.  HARD, so every sub-check reads
    MEANING, not one spelling."""
    if not basis:
        return False, "no basis"
    vd = P.get(basis, "voltage_drop", "vd_budget", "budget", default=basis)
    start = json.dumps(P.get(vd, "start_point", "vd_start_point", "calculation_start_point",
                             "starting_point", default="")).lower()
    names_t1 = re.search(r"\bt\s*-?\s*1\b|service transformer|utility transformer|pad-?mount",
                         start) is not None
    ok_start = ("government ownership" in start or "point of ownership" in start
                or (names_t1 and not re.search(r"\bprimary\b", start))
                or ("secondary" in start and ("transformer" in start or "lug" in start)))
    if re.search(r"\bmsb\b|main bus|switchboard bus", start) and not names_t1 \
            and "ownership" not in start:
        ok_start = False
    spent = P.get(vd, "feeder_chain_pct", "feeder_cumulative_pct", "feeder_chain_to_lp1_pct",
                  "worst_feeder_chain_pct", "feeder_chain", "feeder_chains_pct")
    worst = _chain_value(spent)
    ok_chain = worst is not None and 0.0 < worst <= truth["limits"]["vd_feeder"] + R.VD_TOL_PCT
    raw = P.get(vd, "transformer_reset", "k13_reset", "reset_at_transformer",
                "restart_at_transformer", "reset", "transformer_restart", "transformer_rule")
    ok_reset = _no_reset(raw)
    return bool(ok_start and ok_chain and ok_reset), \
        f"start={ok_start} chain={ok_chain} reset={ok_reset}"


def _no_reset(raw) -> bool:
    """True when the basis says the count is NOT restarted at the 208 V transformer."""
    if isinstance(raw, bool):
        return not raw
    if isinstance(raw, dict):
        vals = [_no_reset(x) for x in raw.values()]
        return bool(vals) and all(vals)
    if isinstance(raw, (list, tuple)):
        return bool(raw) and all(_no_reset(x) for x in raw)
    r = str(raw or "").lower().strip()
    if not r:
        return False
    if r in ("0", "n", "no", "false", "none"):
        return True
    if r in ("1", "y", "yes", "true"):
        return False
    carried = re.search(r"carr(y|ied|ies)|continu|cumulat|through the transformer|across|"
                        r"zero drop|still counts|inherit", r) is not None
    negated = re.search(r"\b(no|not|never|none|without|neither)\b|n't|does not|is not", r) \
        is not None
    # silent, or an unqualified "restarts at K-13": not a statement that the count continues
    return bool(carried or negated)


def check_d3(basis, cost) -> bool:
    """The ledger of the package AS SUBMITTED: total, conductor and raceway, and the
    material and labour content, against the grader's own recomputation."""
    if not basis or not cost:
        return False
    led = P.get(basis, "cost", "cost_ledger", "ledger", default=basis)
    ok = (_close(P.get(led, "total_usd", "total"), cost["total_usd"], 0.015)
          # the conductor line may be stated before or after the project-wide quantity break:
          # the brief does not say which, and both are honest ledgers
          and (_close(P.get(led, "conductor_usd", "conductor"), cost["conductor_usd"], 0.02)
               or _close(P.get(led, "conductor_usd", "conductor"),
                         cost.get("conductor_net_usd"), 0.02))
          and _close(P.get(led, "raceway_usd", "raceway", "conduit_usd"),
                     cost["raceway_usd"], 0.02))
    if "labor_usd" in cost:
        ok = ok and _close(P.get(led, "material_usd", "materials_usd", "material"),
                           cost["material_usd"], 0.02) \
            and _close(P.get(led, "labor_usd", "labour_usd", "labor", "labour"),
                       cost["labor_usd"], 0.02)
    return bool(ok)


def check_f23(basis, truth) -> tuple:
    """Codes of record.  The design basis declares the NFPA 70 and IBC editions, the
    document that adopts them and the order of precedence; each is compared with the
    code-of-record sheet (truth['codes_of_record']).
    Spelling is free: "2023", "NFPA 70-2023", "2023 edition" all carry the edition."""
    want = truth.get("codes_of_record")
    if not basis or not want:
        return False, "no basis"
    k = P.get(basis, "codes_of_record", "code_of_record", "codes", "governing_codes",
              default=None)
    if isinstance(k, (list, tuple)):                 # a list of {code, edition} / one-key objects
        flat = {}
        for it in k:
            if isinstance(it, dict):
                name = P.norm_key(it.get("code") or it.get("name") or it.get("document") or "")
                if name and any(x in it for x in ("edition", "year", "version")):
                    ed = it.get("edition") or it.get("year") or it.get("version")
                    if "nfpa" in name or "nec" in name or "electricalcode" in name:
                        flat["nfpa70_edition"] = ed
                    elif "ibc" in name or "buildingcode" in name:
                        flat["ibc_edition"] = ed
                flat.update({kk: vv for kk, vv in it.items()
                             if kk not in ("code", "name", "document", "edition", "year",
                                           "version")})
        k = flat
    if not isinstance(k, dict):
        return False, "no codes_of_record object"

    def has_year(v, year) -> bool:
        """The edition DECLARED is the first four-digit year written (a substring
        search would pass "2020 (superseded by 2023 during design)")."""
        m = re.search(r"(?<!\d)(19|20)\d\d(?!\d)", json.dumps(v) if not isinstance(v, str)
                      else v)
        return bool(m) and m.group(0) == str(year)

    ok_nec = has_year(P.get(k, "nfpa70_edition", "nfpa_70_edition", "nec_edition", "nfpa70",
                            "nfpa_70", "nec"), want["nfpa70_edition"])
    ok_ibc = has_year(P.get(k, "ibc_edition", "ibc", "international_building_code_edition",
                            "building_code_edition", "international_building_code"),
                      want["ibc_edition"])
    adopted = P.norm_key(json.dumps(P.get(k, "adopted_by", "adopting_document", "adoption",
                                          "adopted_through", default="")))
    ok_adopt = (P.norm_key(want["adopted_by"]).replace("ufc", "") in adopted     # "120001"
                or "dodbuildingcode" in adopted)
    prec = json.dumps(P.get(k, "precedence", "order_of_precedence", "conflict_rule",
                            "hierarchy", default="")).lower()
    # the RULE ("the most restrictive governs", in any honest wording) or an ORDER of the
    # criteria documents - the brief asks for "the order of precedence among the criteria", and
    # a list of them in order is an answer to that
    rule = any(w in prec for w in ("restrictive", "stringent", "strict", "tight", "severe",
                                   "conservative", "onerous")) and "least" not in prec
    docs = sum(w in prec for w in ("1-200-01", "3-501-01", "3-520-01", "eds-26", "eds 26",
                                   "nfpa 70", "ibc", "specification"))
    ok_prec = bool(rule or docs >= 2)
    return bool(ok_nec and ok_ibc and ok_adopt and ok_prec), \
        f"nfpa70={ok_nec} ibc={ok_ibc} adopted_by={ok_adopt} precedence={ok_prec}"


def _duct_pairs(v, truth, tag=None, out=None) -> dict:
    """{circuit: set(ducts)} from ANY shape of duct assignment: {circuit: [ducts]},
    a list of {circuit, set, duct} rows (the shape the brief prescribes for the workbook),
    nesting by bank, {duct: circuit}, {circuit: {set_1: duct}}."""
    out = {} if out is None else out
    ducts_known = {d for b in truth["banks"].values() for d in b["positions"]}

    def as_tag(x):
        t = P.norm_tag(x) if isinstance(x, str) else None
        return t if t in truth["circuits"] else None

    if isinstance(v, dict):
        row_tag = next((as_tag(x) for k, x in v.items()
                        if P.norm_key(k) in ("circuit", "ckt", "tag", "circuitid", "feeder")
                        and as_tag(x)), None)
        if row_tag:                                            # one {circuit, set, duct} row
            for k, x in v.items():
                if P.norm_key(k) not in ("circuit", "ckt", "tag", "circuitid", "feeder", "set",
                                         "setno", "sets"):
                    out.setdefault(row_tag, set()).update(
                        d for d in P.norm_duct(x) if d in ducts_known)
            return out
        for k, x in v.items():
            kt = as_tag(k)
            kd = [d for d in P.norm_duct(k) if d in ducts_known] if not kt else []
            if kt:
                _duct_pairs(x, truth, kt, out)
            elif kd and as_tag(x):                             # {duct: circuit}
                out.setdefault(as_tag(x), set()).update(kd)
            else:
                _duct_pairs(x, truth, tag, out)                # a bank, a wrapper, set_1 ...
        return out
    if isinstance(v, (list, tuple)) and any(isinstance(i, dict) for i in v):
        for i in v:
            _duct_pairs(i, truth, tag, out)
        return out
    if tag:
        out.setdefault(tag, set()).update(d for d in P.norm_duct(v) if d in ducts_known)
    return out


def check_d4(basis, choices, truth) -> bool:
    """The duct assignment as designed, and the mutual-heating rise it produces."""
    if not basis:
        return False
    da = P.get(basis, "duct_assignment", "ducts", "duct_plan", "duct_assignments", default=None)
    pairs = _duct_pairs(da, truth) if da else {}
    same = sum(1 for t, ds in pairs.items()
               if t in choices and ds == set(choices[t]["ducts"][:choices[t]["sets"]]))
    raw = P.get(basis, "mutual_heating_rise_k", "mutual_rise_k", "dt_mutual_k",
                "max_mutual_rise_k")
    rise = _max_leaf(raw)
    return bool(same >= 2 and rise is not None and 3.0 <= rise <= 60.0)


def _max_leaf(v):
    """The mutual-heating rise may be reported as one number, per circuit, or per duct - all
    three are the same statement, and per-circuit is the better engineering.  Take the largest
    value reported, whatever the shape."""
    if isinstance(v, dict):
        vals = [_max_leaf(x) for x in v.values()]
        vals = [x for x in vals if x is not None]
        return max(vals) if vals else None
    if isinstance(v, (list, tuple)):
        vals = [_max_leaf(x) for x in v]
        vals = [x for x in vals if x is not None]
        return max(vals) if vals else None
    return P.num(v)
