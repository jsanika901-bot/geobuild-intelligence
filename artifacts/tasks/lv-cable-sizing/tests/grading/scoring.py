#!/usr/bin/env python3
"""electrical / lv_cable_sizing - constraint families and the per-item score.

items = the circuits of the graded split.
  P = 1 if the wire schedule parses and this circuit's row is present and readable
  satisfied_f = the family's own check (cable_check / basis_check / judge)
  registered_f = at least one of the family's requirement rows (register_map.json) is matched
                 in the candidate's constraint_register.xlsx
  engineered_f = satisfied_f AND registered_f
  p = min(1, precision / 0.6) * |engineered| / 35        (P = 0 passes none)
  G = P * [every HARD family engineered]                 - the objective gate
  A = P * [every family engineered]                      - full compliance
  O = min(1, certified_bound / recomputed installed cost), evaluated only when G = 1
  O' = clip((O - O_base) / (O_max - O_base), 0, 1) ** gamma      (data/o_calibration.json)
  score = 0.40 * p^2 + 0.40 * G * O' + 0.20 * A * O'
  task score = mean over the split's circuits.

WHY O' AND NOT O.  Raw O on this task runs from about 0.19 at the named naive baseline NB-1 to
about 0.24 at gold: the whole optimisation dimension is under 0.05 wide, so a design that ignores every
coupled trade would lose under 5 percent of the objective term, while a single unregistered
hard family zeroes G and A: a loss of about 0.55 at gold's O' (0.62 at O' = 1).  O' rescales the SAME quantity onto the band between NB-1 and a
package 3 percent cheaper than gold.  Raw O is unchanged and still reported.

The family texts are FAMILY_TEXT below; the three judged items take theirs from judge.ITEMS.

D2, D4 and F23 (codes of record) are HARD:
25 hard + 10 soft = 35 families.
"""
from __future__ import annotations

FAMILY_TEXT = {
    "F01": "the circuit length used is the route measured from the plans and the riser diagram, "
           "plus the termination allowances (the allowance is an owner requirement)",
    "F02": "the corrected ampacity of the selection carries the circuit's design current",
    "F03": "the current the conductor must carry is computed by the rule for its circuit type - "
           "e.g. 125 % of continuous load and not less than the device rating for feeders; the "
           "motor, transformer, drive and receptacle rules for those circuits",
    "F04": "the ampacity credited is limited by the termination temperature rating",
    "F05": "duct-bank circuits: Neher-McGrath with the mutual heating of the loaded bank",
    "F06": "tray circuits: free-air ampacity with solar gain and tray grouping",
    "F07": "raceway circuits: ambient correction and conductor adjustment",
    "F08": "the circuit's own voltage-drop limit: feeders and service <= 3 %, branch circuits "
           "<= 3 % - UFC 3-501-01 Permitted Voltage Drop",
    "F09": "cumulative voltage drop at the load <= 5 %, counted from the calculation starting "
           "point - UFC 3-501-01 3-2.7.4.2",
    "F10": "the load assumed for voltage drop is the one this circuit class requires",
    "F11": "fire-pump running and starting voltage drop - separate from the other equipment "
           "because UFC 3-501-01 3-2.7.4.3.2 takes fire-pump conductors out of the general "
           "limits and refers them to NFPA 70 Article 695 (15 % at locked rotor, 5 % running)",
    "F12": "conductor material rules",
    "F13": "minimum conductor size and minimum branch device rating",
    "F14": "conductor size and parallel sets within the listed terminations of the equipment",
    "F15": "equipment grounding conductor, increased with the phase conductor",
    "F16": "raceway fill and jam ratio",
    "F17": "duct assignment: existing, available, one circuit per duct, one duct per set",
    "F18": "cable tray fill",
    "F19": "project size standardisation (five distinct sizes larger than #1 AWG)",
    "F20": "the service entrance is sized to the main bus ampacity, not to the device",
    "F21": "the declared cost ledger reproduces the submitted selections, material and labour "
           "included where they are declared",
    "F22": "no superseded criterion governs any parameter",
    "F23": "codes of record: the design basis declares the NFPA 70 and IBC editions the design "
           "was prepared against, the adopting document and the order of precedence, as the "
           "code-of-record sheet fixes them",
    "S01": "schedule row completeness",
    "S02": "the calculation front sheet (calc_book.xlsx) carries every parameter the "
           "calculation stands on, so a reviewer can reproduce it",
    "S03": "the E-621 contract sheet parses and carries the schedule and a title block",
    "S04": "the ambient temperature and the current-carrying conductor count are indicated",
    "S05": "the governing requirement(s) named per row are ones that actually bind",
    "D1": "design basis: the environmental parameters and where each came from",
    "D2": "design basis: the voltage-drop budget allocation across the chain",
    "D3": "design basis: the cost ledger, material and labour, matching the submitted package",
    "D4": "design basis: the duct assignment and its mutual-heating consequence",
}

# Why each tag.  F*: a violation is an unsafe, unbuildable or unapprovable design.
# D2, D4: a design basis whose voltage-drop budget
# allocation or duct assignment does not describe the design submitted cannot be approved by
# the engineer of record; the engineering beneath them is HARD too (F08/F09, F05/F17).
# F23: a design not declared against the adopted code editions is not approval-ready.
ROW_FAMILIES = ("F01", "F02", "F03", "F04", "F05", "F06", "F07", "F08", "F09", "F10", "F11",
                "F12", "F13", "F14", "F15", "F16", "S01", "S04", "S05")
PKG_FAMILIES = ("F17", "F18", "F19", "F20", "F21", "F22", "F23", "S02", "S03",
                "D1", "D2", "D3", "D4", "J1", "J2", "J3")
ALL_FAMILIES = ROW_FAMILIES + PKG_FAMILIES
N_FAMILIES = len(ALL_FAMILIES)
HARD_EXTRA = ("D2", "D4")
HARD_FAMILIES = tuple(f for f in ALL_FAMILIES if f.startswith("F") or f in HARD_EXTRA)
SOFT_FAMILIES = tuple(f for f in ALL_FAMILIES if f not in HARD_FAMILIES)
assert (len(HARD_FAMILIES), len(SOFT_FAMILIES), N_FAMILIES) == (25, 10, 35)
assert set(FAMILY_TEXT) == {f for f in ALL_FAMILIES if not f.startswith("J")}
PRECISION_FLOOR = 0.6
W_P2, W_OBJ, W_FULL = 0.40, 0.40, 0.20


def item_score(row_fams: dict, pkg_fams: dict, register: dict, P: bool, O_pkg: float,
               o_cal: dict | None) -> dict:
    fams = dict(pkg_fams)
    fams.update(row_fams)
    assert set(fams) == set(ALL_FAMILIES), sorted(set(ALL_FAMILIES) ^ set(fams))
    reg = register.get("matched", {})
    scale = min(1.0, register.get("precision", 0.0) / PRECISION_FLOOR)
    engineered = {f: bool(fams[f]) and bool(reg.get(f)) for f in ALL_FAMILIES}
    n_sat = sum(bool(fams[f]) for f in ALL_FAMILIES)
    n_eng = sum(engineered.values())
    p = (scale * n_eng / N_FAMILIES) if P else 0.0
    G = 1.0 if (P and all(engineered[f] for f in HARD_FAMILIES)) else 0.0
    A = 1.0 if (P and all(engineered.values())) else 0.0
    O = O_pkg if G else 0.0
    if o_cal:
        den = max(1e-9, o_cal["O_max"] - o_cal["O_base"])
        O_prime = max(0.0, min(1.0, (O - o_cal["O_base"]) / den)) ** o_cal.get("gamma", 1)
    else:
        O_prime = O
    score = W_P2 * p * p + W_OBJ * G * O_prime + W_FULL * A * O_prime
    return {"P": 1.0 if P else 0.0, "p": p, "G": G, "A": A, "O": O, "O_prime": O_prime,
            "score": score, "n_satisfied": n_sat, "n_engineered": n_eng,
            "families": fams, "engineered": engineered}
