#!/usr/bin/env python3
"""electrical / lv_cable_sizing - evaluate a complete wire schedule against the pristine truth.

`evaluate(choices, truth)` is a pure function of (pristine truth, candidate selections).
It returns, per circuit, the corrected ampacity the project's own
method gives, the voltage drop, every per-row constraint verdict, and the recomputed installed
cost.
"""
from __future__ import annotations

import math

import nm_model as M
import rules as R


def _sizes_index(size: str) -> int:
    return M.SIZES.index(size)


def duct_thermal(choices: dict, truth: dict, bank: str) -> dict:
    """Mutual-heating temperature rise at every occupied duct of `bank`."""
    b = truth["banks"][bank]
    losses, pos = {}, {}
    for did, xy in b["positions"].items():
        pos[did] = tuple(xy)
    for tag in b["circuits"]:
        ch = choices.get(tag)
        if not ch:
            continue
        c = truth["circuits"][tag]
        cm = M.awg_cmil(ch["size"])
        # current per set, at the load the circuit actually carries (Neher-McGrath uses the
        # operating loss, EDS-26 5.3.4)
        i_set = float(c["connected_a"]) / max(1, int(ch["sets"]))
        w = M.duct_losses_w_per_m(cm, ch["material"], i_set, 90.0, c["phases"])
        for d in ch.get("ducts", [])[: int(ch["sets"])]:
            if d in pos:                  # an id that is not a duct of this bank heats nothing;
                losses[d] = w             # F17 fails on it, the grader must not crash
    rise = {}
    for did in b["positions"]:
        if did in losses:
            rise[did] = M.mutual_rise(losses, pos, did, truth["site"]["rho_backfill_k_m_w"],
                                      {}, truth["site"]["load_factor"])
    return rise


def corrected_ampacity(tag: str, choices: dict, truth: dict, duct_rise: dict) -> dict:
    c = truth["circuits"][tag]
    ch = choices[tag]
    cm = M.awg_cmil(ch["size"])
    mat = ch["material"]
    n_ccc = R.n_conductors(c)
    term_c = R.termination_limit_c(c, truth["equipment"])
    inst = c["install"]
    detail = {"term_c": term_c}
    if inst.startswith("DUCT"):
        bank = inst.split(":", 1)[1]
        b = truth["banks"][bank]
        rises = [duct_rise.get(d, 0.0) for d in ch.get("ducts", [])[: int(ch["sets"])]]
        dt = max(rises) if rises else 0.0
        amp = M.ampacity_duct(cm, mat, 90.0, truth["site"]["earth_ambient_c"],
                              truth["site"]["rho_backfill_k_m_w"], truth["site"]["rho_concrete_k_m_w"],
                              b["depth_in"], b["duct_id_in"], b["duct_od_in"], b["bank_de_in"],
                              n_ccc, dt)
        cap = M.ampacity_raceway(cm, mat, term_c, M.TA_REF_RACEWAY,
                                 M.TRADE_FOR_SIZE[ch["size"]], M.N_CCC_REF)
        detail.update({"dt_mutual": dt, "raw": amp, "termination_cap": cap})
        return {"ampacity": min(amp, cap),
                "ampacity_published": min(amp, R.published_amp(cap)), **detail}
    if inst == "TRAY":
        n_tray = sum(truth["circuits"][t]["phases"] * int(choices[t]["sets"])
                     for t in truth["tray"]["circuits"] if t in choices)
        amp = M.ampacity_air(cm, mat, 90.0, truth["tray"]["ambient_c"], n_tray,
                             truth["site"]["solar_w_m2"])
        cap = M.ampacity_air(cm, mat, term_c, M.TA_REF_AIR, M.N_CCC_REF)
        detail.update({"n_tray_ccc": n_tray, "raw": amp, "termination_cap": cap})
        return {"ampacity": min(amp, cap),
                "ampacity_published": min(amp, R.published_amp(cap)), **detail}
    ta = max(float(c["ambient_c"]), R.MIN_AMBIENT_C)
    trade = M.TRADE_FOR_SIZE[ch["size"]]
    amp90 = M.ampacity_raceway(cm, mat, 90.0, M.TA_REF_RACEWAY, trade, M.N_CCC_REF)
    k_amb = M.ambient_correction(90.0, ta, M.TA_REF_RACEWAY)
    k_grp = M.group_adjustment(n_ccc)
    cap = M.ampacity_raceway(cm, mat, term_c, M.TA_REF_RACEWAY, trade, M.N_CCC_REF)
    detail.update({"amp90": amp90, "k_ambient": k_amb, "k_group": k_grp,
                   "raw": amp90 * k_amb * k_grp, "termination_cap": cap})
    pub = min(R.published_amp(amp90) * R.published_k_ambient(k_amb) * R.published_k_group(k_grp),
              R.published_amp(cap))
    return {"ampacity": min(amp90 * k_amb * k_grp, cap), "ampacity_published": pub, **detail}


def vd_pct(tag: str, choices: dict, truth: dict) -> float:
    c = truth["circuits"][tag]
    ch = choices[tag]
    i_vd = R.i_voltage_drop(c, truth["equipment"])
    raceway = "PVC" if (c["install"].startswith("DUCT") or c["install"] == "TRAY") else "STEEL"
    v = M.vd_volts(i_vd, c["length_ft"], M.awg_cmil(ch["size"]), ch["material"], raceway,
                   c["phases"], c["pf"], int(ch["sets"]))
    base = c["voltage"] if c["phases"] == 3 else c["voltage"]
    return 100.0 * v / base


def path_of(tag: str, truth: dict) -> list:
    out, t = [], tag
    while t:
        out.append(t)
        t = truth["circuits"][t]["parent"]
    return list(reversed(out))


def package_cost(choices: dict, truth: dict) -> dict:
    """Installed cost, and its material / labour content.  The installed prices are the
    sizing quantity; labour is carried alongside and material is
    DEFINED as installed minus labour, so the split can never move the total."""
    pr = truth["prices"]
    lab_c = pr.get("conductor_labor_usd_per_ft")
    lab_t = pr.get("termination_labor_usd_per_set")
    lab_r = pr.get("conduit_labor_usd_per_ft")
    has_split = bool(lab_c and lab_t and lab_r)
    cond_ft = 0.0
    conductor_usd = term_usd = raceway_usd = 0.0
    cond_lab = term_lab = race_lab = 0.0
    per = {}
    for tag, c in truth["circuits"].items():
        ch = choices.get(tag)
        if not ch:
            continue
        sets = int(ch["sets"])
        L = c["length_ft"]
        n_ph = R.n_conductors(c)
        egc = ch.get("egc", R.egc_base(c["ocpd_a"]))
        pcond = pr["conductor_usd_per_ft"][ch["material"]][ch["size"]]
        pegc = pr["conductor_usd_per_ft"]["CU"][egc]
        c_cond = sets * L * (n_ph * pcond + pegc)
        c_term = sets * 2 * pr["termination_usd_per_set"][ch["size"]]
        c_race = 0.0
        trade = None
        if c["install"] == "RACEWAY":
            trade = R.conduit_for(n_ph, M.cable_od_in(M.awg_cmil(ch["size"])),
                                  M.cable_od_in(M.awg_cmil(egc)), ch["size"])
            c_race = sets * L * pr["conduit_usd_per_ft"][f"{trade:g}"]
        if has_split:
            cond_lab += sets * L * (n_ph * lab_c[ch["material"]][ch["size"]] + lab_c["CU"][egc])
            term_lab += sets * 2 * lab_t[ch["size"]]
            if trade is not None:
                race_lab += sets * L * lab_r[f"{trade:g}"]
        cond_ft += sets * L * (n_ph + 1)
        conductor_usd += c_cond
        term_usd += c_term
        raceway_usd += c_race
        per[tag] = round(c_cond + c_term + c_race, 2)
    disc = pr["quantity_break"]
    factor = 1.0 - (disc["discount"] if cond_ft >= disc["threshold_conductor_ft"] else 0.0)
    total = conductor_usd * factor + term_usd + raceway_usd
    # AN OMITTED CIRCUIT IS NOT A SAVING.  The objective is a PACKAGE quantity, so
    # a schedule that leaves a circuit out would otherwise be cheaper and lift O' on every other row.
    # A circuit that is missing or unreadable is charged
    # what the named naive baseline pays for it (truth["missing_circuit_charge_usd"]).
    missing = [t for t in truth["circuits"] if t not in choices]
    charge = truth.get("missing_circuit_charge_usd", {})
    missing_usd = sum(float(charge.get(t, 0.0)) for t in missing)
    total += missing_usd
    out = {"total_usd": round(total, 2), "conductor_usd": round(conductor_usd, 2),
           "missing_circuits": missing, "missing_circuit_charge_usd": round(missing_usd, 2),
           "conductor_net_usd": round(conductor_usd * factor, 2),
           "termination_usd": round(term_usd, 2), "raceway_usd": round(raceway_usd, 2),
           "conductor_ft": round(cond_ft, 1), "quantity_break_applied": factor < 1.0,
           "per_circuit_usd": per}
    if has_split:
        # the quantity break applies to the installed conductor price, material and labour alike
        labor = round(cond_lab * factor + term_lab + race_lab, 2)
        out["labor_usd"] = labor
        out["material_usd"] = round(out["total_usd"] - labor, 2)
    return out


def evaluate(choices: dict, truth: dict) -> dict:
    """Full feasibility + cost evaluation.  Returns per-circuit verdicts and package facts."""
    duct_rise = {}
    for bank in truth["banks"]:
        duct_rise.update(duct_thermal(choices, truth, bank))
    rows, vdp = {}, {}
    for tag in truth["circuits"]:
        if tag in choices:
            vdp[tag] = vd_pct(tag, choices, truth)
    for tag, c in truth["circuits"].items():
        ch = choices.get(tag)
        if not ch:
            rows[tag] = {"present": False}
            continue
        amp = corrected_ampacity(tag, choices, truth, duct_rise)
        need = R.i_ampacity(c, truth["equipment"], None)
        sets = int(ch["sets"])
        path = path_of(tag, truth)
        feeder_cum = sum(vdp.get(t, 0.0) for t in path
                         if truth["circuits"][t]["cls"] in R.FEEDER_CLASSES)
        own = vdp.get(tag, 0.0)
        total_cum = sum(vdp.get(t, 0.0) for t in path)
        rows[tag] = {
            "present": True, "ampacity_per_set": amp["ampacity"],
            "ampacity_total": amp["ampacity"] * sets, "required_a": need,
            # adequate under EITHER reading of the corpus: the unrounded model or the
            # published tables (rules.published_amp)
            "ampacity_ok": max(amp["ampacity"], amp["ampacity_published"]) * sets >= need - 1e-6,
            # adequate under BOTH readings - what the reference design is held to
            "ampacity_ok_both": min(amp["ampacity"], amp["ampacity_published"]) * sets
            >= need - 1e-6,
            "vd_pct": own, "feeder_cum_pct": feeder_cum, "total_cum_pct": total_cum,
            "detail": amp}
    return {"rows": rows, "cost": package_cost(choices, truth), "duct_rise": duct_rise}
