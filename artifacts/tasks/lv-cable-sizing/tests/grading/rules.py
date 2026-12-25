#!/usr/bin/env python3
"""electrical / lv_cable_sizing - the project's sizing rules, one implementation.

Every rule here is stated in a SHIPPED document:
  * UFC 3-501-01 (27 Nov 2024)  - voltage-drop limits, calculation start point, VD load rules,
                                  underground Neher-McGrath, service conductors vs main bus,
                                  15 % spare capacity, fire-pump exception
  * UFC 3-520-01 (16 Jan 2025)  - 60/75 C termination sizing columns, copper below #4,
                                  minimum #12 / 20 A, ambient correction floor, right-angle
                                  routing, termination size limits, spare capacity
  * EDS-26 6.1, 6.2 (shipped)   - concrete encasement, burial depth, conduit fill / jam ratio
  * NSA-WR EDS-26 rev 4         - the project's own methods: Neher-McGrath formulation,
                                  termination allowance, EGC table, SKU cap, tray fill
"""
from __future__ import annotations

import math

import nm_model as M

# ------------------------------------------------------------------ classification
FEEDER_CLASSES = {"SERVICE", "FEEDER", "XFMR_PRI", "XFMR_SEC"}
# UFC 3-501-01 3-2.7.4.3.2 b/c/d/e: these are feeders in NFPA 70 terms but are held to the
# BRANCH-CIRCUIT voltage-drop limit
BRANCH_FOR_VD = {"MOTOR", "ACEQ", "VFD", "ELEV", "LIGHT", "RECEP", "APPL"}
VD_FEEDER_LIMIT = 3.0
VD_BRANCH_LIMIT = 3.0
VD_TOTAL_LIMIT = 5.0
FIRE_PUMP_RUN_LIMIT = 5.0      # NFPA 70 Art. 695 as adopted by EDS-26 4.6.3
FIRE_PUMP_START_LIMIT = 15.0
SKU_CAP = 5                    # EDS-26 3.4.2: distinct phase sizes LARGER than #1 AWG
TERMINATION_ALLOWANCE_FT = 8.0  # EDS-26 4.2.4, per equipment termination (two per circuit)
MIN_AMBIENT_C = 25.0           # UFC 3-520-01 3-6.3.2


def route_length_ft(plan_ft: float, rise_ft: float) -> float:
    """EDS-26 4.2.4 / UFC 3-520-01 3-6.3.2: orthogonal plan run + all vertical rises +
    one termination allowance at each end."""
    return plan_ft + rise_ft + 2.0 * TERMINATION_ALLOWANCE_FT


def i_ampacity(c: dict, eq: dict, xfmr: dict | None) -> float:
    """Design current the conductor's CORRECTED ampacity must equal or exceed."""
    cls = c["cls"]
    if cls == "SERVICE":
        # UFC 3-501-01 3-2.3.2: not less than the ampacity of the main bus in the service
        # entrance equipment - NOT the rating of the protective device
        return float(eq[c["to"]]["bus_a"])
    if cls == "FEEDER":
        return max(float(c["ocpd_a"]), 1.25 * float(c["connected_a"]))
    if cls == "XFMR_PRI":
        return 1.25 * float(c["connected_a"])
    if cls == "XFMR_SEC":
        return 1.25 * float(c["connected_a"])
    if cls in ("MOTOR", "ACEQ", "VFD", "ELEV", "FIREPUMP"):
        return 1.25 * float(c["connected_a"])
    # lighting / receptacle / hard-wired appliance branch circuits are protected at their
    # ampacity: the conductor carries the device rating
    return float(c["ocpd_a"])


def i_voltage_drop(c: dict, eq: dict) -> float:
    """UFC 3-501-01 3-2.7.4.3 - the load assumed for the voltage-drop calculation."""
    cls = c["cls"]
    if cls in ("SERVICE", "FEEDER"):
        return float(c["ocpd_a"])                      # 100 % of the device nominal rating
    if cls == "XFMR_SEC":
        return float(c["connected_a"])                 # transformer nominal output rating
    if cls == "XFMR_PRI":
        return 1.06 * float(c["connected_a"])          # secondary equivalent + 6 % loss load
    if cls in ("MOTOR", "ACEQ", "VFD", "ELEV", "FIREPUMP"):
        return float(c["connected_a"])                 # FLA / nameplate RLA / max input current
    if cls == "RECEP":
        return 0.80 * float(c["ocpd_a"])               # 80 % of the circuit capacity
    return float(c["connected_a"])                     # lighting, hard-wired appliance


def termination_limit_c(c: dict, eq: dict) -> int:
    """UFC 3-520-01 3-6.3.1 plus the equipment's own listed lug temperature rating."""
    ufc = 60 if float(c["ocpd_a"]) <= 100.0 else 75
    lugs = [eq[t]["lug_c"] for t in (c["from"], c["to"]) if t in eq]
    return int(min([ufc] + lugs))


def min_size_ok(size: str, material: str) -> bool:
    cm = M.awg_cmil(size)
    if cm < M.awg_cmil("12"):
        return False
    # UFC 3-520-01 3-6.3.1: #6 AWG and smaller must be copper
    if material.upper() != "CU" and cm < M.awg_cmil("4"):
        return False
    return True


# EQUIPMENT GROUNDING CONDUCTOR MINIMUMS.
# EDS-26 5.7 sizes the equipment grounding conductor by NFPA 70 Table 250.122, which it CITES:
# the code is adopted by reference (UFC 1-200-01, sheet G-001) and the data room does not
# reproduce it.

# What follows is the grader's check data - the copper minimums of
# that table at the standard device ratings up to the largest rating on this project (1600 A)
# - and it never reaches world_files/.  No circuit here carries a device above 1600 A.
EGC_TABLE = [(20, "12"), (60, "10"), (100, "8"), (200, "6"), (300, "4"), (400, "3"),
             (500, "2"), (600, "1"), (800, "1/0"), (1000, "2/0"), (1200, "3/0"),
             (1600, "4/0")]


def egc_base(ocpd_a: float) -> str:
    for lim, size in EGC_TABLE:
        if ocpd_a <= lim + 1e-9:
            return size
    return EGC_TABLE[-1][1]


def egc_required(ocpd_a: float, phase_size: str, phase_min_size: str) -> str:
    """EDS-26 5.7 / UFC 3-501-01 3-2.7.2: where the phase conductor is upsized for voltage
    drop, the equipment grounding conductor is increased in the same circular-mil ratio."""
    base = egc_base(ocpd_a)
    ratio = M.awg_cmil(phase_size) / M.awg_cmil(phase_min_size)
    if ratio <= 1.0 + 1e-9:
        return base
    need = M.awg_cmil(base) * ratio
    for s in M.SIZES:
        if M.awg_cmil(s) >= need - 1e-6:
            return s
    return M.SIZES[-1]


# ------------------------------------------------------------------ conduit fill (EDS-26 6.1)
CONDUIT_ID = {0.75: 0.824, 1.0: 1.049, 1.25: 1.380, 1.5: 1.610, 2.0: 2.067, 2.5: 2.469,
              3.0: 3.068, 3.5: 3.548, 4.0: 4.026, 5.0: 5.047, 6.0: 6.065}
TRADE_SIZES = sorted(CONDUIT_ID)



# A single-phase circuit on this project is 208 V LINE-TO-LINE, TWO-WIRE (EDS-26 5.2): it has
# TWO insulated conductors, not one.

def n_conductors(c: dict) -> int:
    return 3 if int(c["phases"]) == 3 else 2


# THE PUBLISHED-TABLE READING.  The cable engineering data prints its ampacities in whole
# amperes and its correction factors to two (ambient) and three (grouping) decimals, and
# EDS-26 5.2 / 5.5 tell the engineer to READ those tables.  The grader's model carries the
# unrounded numbers.  Both are legitimate readings of the corpus, and a HARD family must not
# turn on which one was used: #3 AL prints 65 A at 60 C, the model says 64.73 A.

def published_amp(a: float) -> float:
    return float(int(round(a)))


def published_k_ambient(k: float) -> float:
    return round(k, 2)


def published_k_group(k: float) -> float:
    return round(k, 3)


# The same rounding reaches voltage drop through the printed R (4 decimals) and X columns: up
# to 0.3 percent of the drop on the largest conductors, i.e. 0.01 of a percentage point at a
# 3 percent limit.  Limits are therefore judged with this allowance, in percentage points.
VD_TOL_PCT = 0.02


def conduit_for(n_cond: int, od_in: float, egc_od_in: float, size: str | None = None) -> float:
    """The raceway trade size of the project: the reference trade size the cable engineering
    data lists for that conductor (paragraph 4.4 - the size at which its raceway ampacities
    are computed), increased if that size would not satisfy the 40 percent fill limit of
    EDS-26 6.1 or would fall in the jam-ratio band."""
    area = n_cond * math.pi / 4 * od_in ** 2 + math.pi / 4 * egc_od_in ** 2
    start = M.TRADE_FOR_SIZE.get(size, TRADE_SIZES[0]) if size else TRADE_SIZES[0]
    for t in TRADE_SIZES:
        if t < start - 1e-9:
            continue
        cid = CONDUIT_ID[t]
        if area > 0.40 * math.pi / 4 * cid ** 2:
            continue
        if n_cond == 3 and 2.8 <= cid / od_in <= 3.2:      # jam ratio band, EDS-26 6.1
            continue
        return t
    return TRADE_SIZES[-1]
