#!/usr/bin/env python3
"""Grader for `constructability_4d`.

Scores the method package a construction engineer issues for a three-lift frame
extension over an occupied ground floor: the construction sequence, the
temporary-works design, the stability check sheet, the workspace and resource
occupancy report, the constraint register and the method note.

Structure:

* twenty-nine constraint families (fourteen hard, fifteen soft), every one
  traced to a clause in a shipped document;
* the objective is each zone-lift's temporary-works cost plus the programme cost
  of the day it finishes, against a certified bound taken over the
  precedence-and-strength-gain relaxation, awarded only when every hard family
  passes;
* the solver's constraint register is scored and a hard requirement missing from
  it forfeits the objective credit of the zone-lifts it binds, with
  precision counting only rows that should not have been filed;
* the run goes through gradelib.runner, so candidate artifacts are read as data,
  limits are deterministic, and every exit path leaves a score.

**The programme is re-simulated, not compared with a key.** The solver's own
start and finish days are replayed against a pristine copy of the site model:
every shipped precedence edge, the strength-gain age the solver's own striking
method demands, the daily crane hours, the daily yard stock, the daily gang
count, the laydown, the workspace and the two means of egress are all recomputed
from the rows the solver wrote. A programme in a different order is not wrong. A
programme whose occupancy report does not agree with the programme it declares
is.

Every design rule is re-implemented here from the
shipped catalogues and the shipped clauses, because an engine shared with the
key can only ever agree with it.
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
# A packaged grader may sit too near / to have a fourth parent.
_candidates = [_HERE]
if len(_HERE.parents) > 3:
    _candidates.append(_HERE.parents[3] / "scripts" / "field_eng")
for _cand in _candidates:
    if (_cand / "gradelib" / "__init__.py").exists():
        sys.path.insert(0, str(_cand))
        break

import gradelib as gl  # noqa: E402

# ---- thresholds. EVERY ONE of these is disclosed in instruction.md, under
# "The tolerances the verifier applies": a
# threshold the solver cannot see is a cliff it cannot aim for, and three of
# these gate HARD families.


REGISTER_RECALL_FLOOR = 0.55
REGISTER_VALUE_FLOOR = 0.40
NOTE_MIN_WORDS = 200
LOAD_TOL = 0.02          # declared design load vs recomputed
DEMAND_TOL = 0.05        # declared lateral demand vs recomputed
VOLUME_TOL = 0.05        # declared workspace volume vs recomputed
RADIUS_TOL_FT = 2.0

ACTIVITY_TYPES = ["COL", "SCAF", "SHOR", "RBAR", "POUR", "STRK", "SCST"]
LATERAL_SYSTEMS = {"temporarybracing", "adjacentdiaphragm"}
ACCESS_MEANS = {"stairtower", "hookonladder", "attachableladder",
                "stairwaytypeladder", "portableladder", "integralaccessframe"}
FALL_PROTECTION = {"guardrail", "personalfallarrest", "both",
                   "guardrailandpersonalfallarrest"}
REQUIRED_ENCROACHMENT_OPTION = "option3"
YES = {"yes", "y", "true", "1", "required", "provided"}

REQUIRED_FILES = {
    "construction_sequence.csv": ["activity_id", "zone", "level", "activity_type",
                                  "predecessors", "duration_days", "start_day",
                                  "finish_day", "crew", "crane_hours",
                                  "workspace_volume_cf"],
    "stability_check.csv": ["stage_id", "zone", "level", "lateral_system",
                            "demand_lb", "capacity_lb", "verdict"],
    "occupancy_report.csv": ["zone_lift", "zone", "level", "occupied_from_day",
                             "occupied_to_day", "shored_from_day", "shored_to_day",
                             "crane_hours_total", "laydown_units"],
    "constraint_register.csv": ["requirement", "document", "clause", "value", "unit",
                                "items_bound"],
}


# One implementation, in gradelib.
_norm = gl.norm_key


_f = gl.as_float


def _get(d, *keys, default=None):
    """Read a key out of a solver-supplied JSON object, tolerating naming."""
    if not isinstance(d, dict):
        return default
    lookup = {_norm(k): v for k, v in d.items()}
    for k in keys:
        if _norm(k) in lookup:
            return lookup[_norm(k)]
    return default


# =========================================================== the site, re-read

class Site:
    """A pristine copy of the design, the catalogues and the site's parameters,
    with every rule the package is checked against re-implemented from them."""

    def __init__(self, model: dict, spec: dict):
        self.m = model
        self.spec = spec
        self.zl = model["zone_lifts"]
        self.zones = model["site"]["zones"]
        self.levels = model["site"]["levels"]
        self.cat = model["catalogue"]
        self.acts = {a["activity_id"]: a for a in model["activities"]}
        self.by_zl: dict[str, list[dict]] = defaultdict(list)
        for a in model["activities"]:
            self.by_zl[a["zone_lift"]].append(a)
        self.posts = {p["post_type"]: p for p in self.cat["shore_posts"]}
        self.systems = {s["system"]: s for s in self.cat["scaffold"]}
        self.plank = self.cat["plank"]
        self.positions = {p["position_id"]: p for p in self.cat["crane_positions"]}

    # ---- 29 CFR 1926.451(c)(1)(ii): where the ties go ---------------------
    def tie_levels(self, height_ft: float, base_ft: float, frame_ft: float):
        if base_ft <= 0 or height_ft / base_ft <= 4.0 + 1e-9:
            return []
        n = int(math.floor(height_ft / frame_ft))
        members = [round(k * frame_ft, 3) for k in range(1, n + 1)]
        if not members:
            return []
        step = 20.0 if base_ft <= 3.0 else 26.0
        four = 4.0 * base_ft
        out: list[float] = []
        t = four
        while t <= height_ft + 1e-9:
            lv = min(members, key=lambda mm: (abs(mm - t), mm))
            if lv not in out:
                out.append(lv)
            t += step
        if not out:
            out.append(members[-1])
        if height_ft - out[-1] > four + 1e-9:
            out.append(members[-1])
        return sorted(set(out))

    def tie_columns(self, face_ft: float) -> int:
        return max(2, int(math.ceil(face_ft / 30.0)) + 1)

    def rest_platforms(self, height_ft: float) -> int:
        return 0 if height_ft <= 35.0 else int(math.ceil(height_ft / 35.0)) - 1

    # ---- 29 CFR 1926.451(a)(1): four times the maximum intended load ------
    def intended_load(self, duty: str) -> float:
        d = self.cat["duty_loads"].get(duty)
        if d is None:
            return 0.0
        return d["workers"] * self.cat["worker_lb"] + d["material_lb"]

    def min_planks(self, intended: float) -> int:
        denom = self.plank["ultimate_capacity_lb"] - self.plank["weight_lb"]
        return max(int(math.ceil(4.0 * intended / denom)),
                   int(math.ceil(18.0 / self.plank["width_in"])))

    def crane_capacity(self, radius_ft: float) -> float:
        chart = self.cat["crane_chart"]
        if radius_ft <= chart[0]["radius_ft"]:
            return float(chart[0]["rated_capacity_lb"])
        for a, b in zip(chart, chart[1:]):
            if radius_ft <= b["radius_ft"]:
                f = (radius_ft - a["radius_ft"]) / (b["radius_ft"] - a["radius_ft"])
                return a["rated_capacity_lb"] + f * (
                    b["rated_capacity_lb"] - a["rated_capacity_lb"])
        return 0.0

    def table_a(self, kv: float) -> float:
        for row in self.cat["table_a"]:
            if kv <= row["voltage_kv_upper"]:
                return float(row["min_clearance_ft"])
        return 45.0

    def radius_to(self, zl: str, position: str):
        p = self.positions.get(position)
        if p is None:
            return None
        Z = self.zones[self.zl[zl]["zone"]]
        cx = (Z["x0_ft"] + Z["x1_ft"]) / 2.0
        cy = (Z["y0_ft"] + Z["y1_ft"]) / 2.0
        return math.hypot(p["x_ft"] - cx, p["y_ft"] - cy)

    def workspace_volume(self, zl: str, act_type: str, scaf: dict | None) -> float:
        Z = self.zl[zl]
        if act_type in ("SCAF", "SCST"):
            base = _f(_get(scaf or {}, "base_width_ft")) or 0.0
            return Z["face_length_ft"] * base * Z["scaffold_height_ft"]
        return Z["area_sf"] * Z["clear_height_ft"]


# ================================================================== the plan

def read_sequence(site: Site, rows: list[dict]) -> dict:
    """Everything the checks need out of the solver's own programme."""
    plan: dict[str, dict] = {}
    unknown: list[str] = []
    bad_arith: list[str] = []
    for r in rows:
        aid = str(r.get("activityid", "")).strip()
        if aid not in site.acts:
            if aid:
                unknown.append(aid)
            continue
        s, f = _f(r.get("startday")), _f(r.get("finishday"))
        d = _f(r.get("durationdays"))
        if s is None or f is None:
            bad_arith.append(f"{aid}: start/finish not numeric")
            continue
        want = site.acts[aid]["duration_days"]
        if d is None or abs(d - want) > 1e-6:
            bad_arith.append(f"{aid}: duration {r.get('durationdays')!r} against the "
                             f"issued {want}")
        if abs((f - s) - want) > 1e-6:
            bad_arith.append(f"{aid}: finish - start = {f - s:g}, duration {want}")
        plan[aid] = {"row": r, "start": s, "finish": f,
                     "type": site.acts[aid]["activity_type"],
                     "zone_lift": site.acts[aid]["zone_lift"],
                     "crane_hours": site.acts[aid]["crane_hours"]}
    return {"plan": plan, "unknown": unknown, "bad_arith": bad_arith}


def daily_profiles(site: Site, plan: dict, tw_zl: dict) -> dict:
    """Replay the solver's programme and recompute every daily demand."""
    crane = defaultdict(float)
    crews = defaultdict(int)
    shored = defaultdict(float)
    scaf = defaultdict(float)
    lay = defaultdict(int)
    core = defaultdict(int)
    for aid, p in plan.items():
        a, b = int(p["start"]), int(p["finish"])
        d = max(1, b - a)
        for day in range(a, b):
            crane[day] += p["crane_hours"] / d
            crews[day] += 1
    frac = site.spec["reshore_stock_fraction"]
    for zl in site.zl:
        Z = site.zl[zl]
        sh = plan.get(f"{zl}.SHOR")
        st = plan.get(f"{zl}.STRK")
        po = plan.get(f"{zl}.POUR")
        if sh and st:
            for day in range(int(sh["start"]), int(st["finish"])):
                shored[day] += Z["area_sf"]
                if Z["stair_core"]:
                    core[(Z["level"], day)] += 1
        if sh and po:
            for day in range(int(sh["start"]), int(po["finish"])):
                lay[day] += Z["laydown_units"]
        sc, ss = plan.get(f"{zl}.SCAF"), plan.get(f"{zl}.SCST")
        if sc and ss:
            for day in range(int(sc["start"]), int(ss["finish"])):
                scaf[day] += Z["face_length_ft"]
        # reshoring occupies the yard from the strike to the full-strength age
        rec = _get(tw_zl.get(zl, {}), "reshore", default={}) or {}
        if st and po and _norm(_get(rec, "required", "reshore_required",
                                    default="")) in YES:
            end = max(int(st["finish"]),
                      int(po["finish"]) + int(site.spec["full_strength_days"]))
            for day in range(int(st["finish"]), end):
                shored[day] += frac * Z["area_sf"]
    return {"crane": crane, "crews": crews, "shored": shored, "scaffold": scaf,
            "laydown": lay, "core": core}


# ================================================================== grading

def grade(submission: Path, truth_dir: Path, world: Path) -> dict:
    truth = json.loads((truth_dir / "truth.json").read_text())
    splits = json.loads((truth_dir / "splits.json").read_text())
    spec = json.loads((truth_dir / "spec.json").read_text())
    model = json.loads((truth_dir / "model.json").read_text())
    reg_map_raw = json.loads((Path(__file__).parent / "register_map.json").read_text())
    graded = gl.graded_items(splits)
    site = Site(model, spec)

    parsed = {n: gl.parse_table(submission / n, required_columns=c)
              for n, c in REQUIRED_FILES.items()}
    note = gl.parse_markdown(submission / "method_note.md", min_words=NOTE_MIN_WORDS)
    tw_parsed = gl.parse_json(submission / "temporary_works.json")
    pkg_ok = all(p.ok for p in parsed.values()) and note.ok and tw_parsed.ok

    tw_obj = tw_parsed.obj if tw_parsed.ok and isinstance(tw_parsed.obj, dict) else {}
    tw_zl = _get(tw_obj, "zone_lifts", "zonelifts", "zones", default=None)
    if not isinstance(tw_zl, dict):
        tw_zl = {k: v for k, v in tw_obj.items() if isinstance(v, dict)}
    tw_zl = {str(k).strip(): v for k, v in tw_zl.items() if isinstance(v, dict)}

    seq = read_sequence(site, parsed["construction_sequence.csv"].rows or [])
    plan = seq["plan"]
    prof = daily_profiles(site, plan, tw_zl)

    # ---- work the programme leaves out is charged, not forgiven -------------
    #
    # Every package-wide limit below is drawn on by EVERY zone-lift on the site,
    # the dev split included: there is one yard, one crane shift, one laydown
    # and one completion date. The instruction says so -- "cover every zone-lift
    # in the zone work schedule, and carry every activity in the issued activity
    # list". Charging a package nothing for activities it leaves out would let
    # the peaks it reports fall and make limits it could not meet meetable:
    # withholding unscored work would buy yard stock.
    
    
    
    #
    # These limits are MAXIMA over a day, not sums, so an activity that is not
    # in the programme has no additive bound to charge: where its day falls is
    # exactly what the package declined to say. The grader therefore reads the
    # silence the way an engineer has to -- conservatively.
    #
    # The missing work is charged AT THE BUSIEST DAY the package does declare: its
    # own unavoidable daily draw (an activity's crane hours over its issued
    # duration; a zone-lift's shored area, scaffold face, laydown and gang)
    # is added to the peak, and the programme cannot finish before the earliest
    # day the issued logic allows the missing work to finish. A complete
    # programme is charged nothing here.
    
    unprogrammed = sorted(a for a in site.acts if a not in plan)
    part_zl = sorted({site.acts[a]["zone_lift"] for a in unprogrammed})
    charge = {
        "crane": sum(site.acts[a]["crane_hours"]
                     / max(1.0, float(site.acts[a]["duration_days"]))
                     for a in unprogrammed),
        "shored": sum(site.zl[z]["area_sf"] for z in part_zl),
        "scaffold": sum(site.zl[z]["face_length_ft"] for z in part_zl),
        "laydown": sum(site.zl[z]["laydown_units"] for z in part_zl),
        "crews": len(part_zl),
        # the egress rule counts shored stair cores on ONE level at a time
        "cores": max((sum(1 for z in part_zl if site.zl[z]["stair_core"]
                          and site.zl[z]["level"] == lv)
                      for lv in {site.zl[z]["level"] for z in part_zl}), default=0),
        "finish_day": max((truth[z]["cpm_earliest_finish_day"]
                           for z in part_zl if z in truth), default=0.0),
    }

    stab_by = {}
    for r in parsed["stability_check.csv"].rows or []:
        key = f"{str(r.get('level', '')).strip()}-{str(r.get('zone', '')).strip()}"
        stab_by.setdefault(key, r)
    occ_by = {str(r.get("zonelift", "")).strip(): r
              for r in (parsed["occupancy_report.csv"].rows or [])}
    reg_rows = parsed["constraint_register.csv"].rows or []

    # ---- the constraint register, and the forfeits -------------------------
    # `value_from` names the grading/data key the number is derived into, and
    # gradelib reads it from there; a literal is only legal where no derived
    # number exists, and then `value_note` records what it was transcribed
    # from.
    
    entries = [gl.MapEntry(req_id=e["req_id"], tier=e["tier"], documents=e["documents"],
                           clauses=e["clauses"], value=gl.entry_value(e, truth_dir),
                           tol=e.get("tol", 0.0), unit=e.get("unit", ""),
                           binds=e.get("binds") or graded)
               for e in reg_map_raw["entries"]]
    distractors = [gl.Distractor(label=d["label"], documents=d["documents"],
                                 clauses=d.get("clauses", []))
                   for d in reg_map_raw.get("distractors", [])]
    reg_result = gl.score_register(
        [{"document": r.get("document"), "clause": r.get("clause"),
          "value": _f(r.get("value"))} for r in reg_rows],
        entries, distractors, recall_floor=REGISTER_RECALL_FLOOR)

    # ---- the four package-wide checks (the coupling) ------------------------
    deadline = spec["programme_deadline_days"]
    finish_all = max(max((p["finish"] for p in plan.values()), default=0.0),
                     float(charge["finish_day"]))
    deadline_ok = bool(plan) and finish_all <= deadline + 1e-9
    crane_peak = max(prof["crane"].values(), default=0.0) + charge["crane"]
    crane_ok = crane_peak <= spec["crane_shift_hours"] + 1e-6
    shored_peak = max(prof["shored"].values(), default=0.0) + charge["shored"]
    scaf_peak = max(prof["scaffold"].values(), default=0.0) + charge["scaffold"]
    stock_ok = (shored_peak <= spec["shoring_stock_sf"] + 1e-6
                and scaf_peak <= spec["scaffold_stock_ft"] + 1e-6)
    crew_peak = max(prof["crews"].values(), default=0) + charge["crews"]
    crew_ok = crew_peak <= spec["crew_cap"]
    lay_peak = max(prof["laydown"].values(), default=0) + charge["laydown"]
    lay_ok = lay_peak <= spec["laydown_capacity_units"]
    core_peak = max(prof["core"].values(), default=0) + charge["cores"]
    egress_ok = core_peak <= spec["egress_cores_shored_max"]
    charge_note = (
        f"; includes the charge for {len(unprogrammed)} activities across "
        f"{len(part_zl)} zone-lifts the programme does not carry"
        if unprogrammed else "")

    # ---- workspace: one zone-lift at a time in a zone -----------------------
    spans: dict[str, tuple[float, float]] = {}
    for zl in site.zl:
        got = [plan[f"{zl}.{t}"] for t in ACTIVITY_TYPES if f"{zl}.{t}" in plan]
        if got:
            spans[zl] = (min(g["start"] for g in got), max(g["finish"] for g in got))
    clashes: dict[str, list[str]] = defaultdict(list)
    by_zone: dict[str, list[str]] = defaultdict(list)
    for zl in spans:
        by_zone[site.zl[zl]["zone"]].append(zl)
    for zone, members in by_zone.items():
        for i, a in enumerate(sorted(members)):
            for b in sorted(members)[i + 1:]:
                (a0, a1), (b0, b1) = spans[a], spans[b]
                if a0 < b1 and b0 < a1:
                    clashes[a].append(b)
                    clashes[b].append(a)
    # A zone-lift the programme does not carry still has to be built in its
    # zone, and the package has not said when. Exclusive occupation of the zone
    # cannot be certified against work whose dates were withheld, so the
    # missing zone-lift is charged as an occupant -- the same conservative
    # reading of silence as the peaks above.
    for z in part_zl:
        for other in by_zone.get(site.zl[z]["zone"], []):
            clashes[other].append(z)

    # ---- the method note (encode what can be encoded) -----------------------
    text = (note.obj or "") if note.ok else ""
    low = text.lower()
    revision_resolved = (
        bool(re.search(r"(revision\s*b|rev\.?\s*b)", low))
        and bool(re.search(r"(revision\s*c|rev\.?\s*c)", low))
        and bool(re.search(r"(revision\s*a|rev\.?\s*a)", low))
        and bool(re.search(r"(supersed|governs?|takes\s+precedence|in\s+force|"
                           r"not\s+been\s+used|no\s+value\s+has\s+been\s+taken)", low)))
    method_stated = (
        bool(re.search(r"reshor", low))
        and bool(re.search(r"(strike|struck|striking)", low))
        and bool(re.search(r"(governing\s+constraint|governs\s+each|per\s+zone|"
                           r"zone\s+by\s+zone|governing\s+the\s+zone)", low))
        and bool(re.search(r"(margin|headroom|utilisation|utilization|factor\s+of)", low)))

    designer_ok = (not gl.is_placeholder(_get(tw_obj, "designer", "qualified_designer"))
                   and not gl.is_placeholder(_get(tw_obj, "drawing_reference",
                                                  "drawings", "drawing_ref")))

    # The programme is one coupled site schedule, so logic defects in an activity outside the
    # scored split must not disappear. Validate every issued activity before entering the
    # per-zone-lift loop and apply the result to every scored item.
    programme_logic_errors = list(seq["bad_arith"])
    programme_logic_errors.extend(f"unknown activity id {aid}" for aid in seq["unknown"])
    for aid, issued in site.acts.items():
        p = plan.get(aid)
        if p is None:
            programme_logic_errors.append(f"{aid}: missing from the programme")
            continue
        for label in ("start", "finish"):
            day = p[label]
            if day < -1e-9 or abs(day - round(day)) > 1e-6:
                programme_logic_errors.append(
                    f"{aid}: {label} day {day} is not a whole day >= 0")
        want = issued["duration_days"]
        if abs((p["finish"] - p["start"]) - want) > 1e-6:
            programme_logic_errors.append(
                f"{aid}: finish - start = {p['finish'] - p['start']:g}, "
                f"the issued duration is {want}")
        for predecessor in (issued["predecessors"].split(";")
                            if issued["predecessors"] else []):
            if predecessor not in plan:
                programme_logic_errors.append(
                    f"{aid}: predecessor {predecessor} is not in the programme")
            elif p["start"] < plan[predecessor]["finish"] - 1e-9:
                programme_logic_errors.append(
                    f"{aid} starts on day {p['start']:g}, before predecessor "
                    f"{predecessor} finishes on {plan[predecessor]['finish']:g}")
        declared_type = str(p["row"].get("activitytype", "")).strip()
        if declared_type and _norm(declared_type) != _norm(issued["activity_type"]):
            programme_logic_errors.append(
                f"{aid}: activity_type {declared_type!r} does not match "
                f"{issued['activity_type']!r}")

    # ---- families -----------------------------------------------------------
    src = reg_map_raw["family_sources"]
    spec_families = [
        ("F01_precedence_logic", gl.HARD),
        ("F02_strength_gain", gl.HARD),
        ("F03_shoring_capacity", gl.HARD),
        ("F04_reshoring", gl.HARD),
        ("F05_stage_stability", gl.HARD),
        ("F06_scaffold_capacity", gl.HARD),
        ("F07_platform_width", gl.HARD),
        ("F08_guardrail_height", gl.HARD),
        ("F09_tie_and_ratio", gl.HARD),
        ("F10_crane_single_shift", gl.HARD),
        ("F11_yard_stock", gl.HARD),
        ("F12_workspace_exclusive", gl.HARD),
        ("F13_programme_deadline", gl.HARD),
        ("F14_occupancy_agrees", gl.HARD),
        ("F15_gang_cap", gl.SOFT),
        ("F16_laydown_capacity", gl.SOFT),
        ("F17_egress_two_means", gl.SOFT),
        ("F18_crane_capacity", gl.SOFT),
        ("F19_power_line_clearance", gl.SOFT),
        ("F20_scaffold_foundation", gl.SOFT),
        ("F21_scaffold_access", gl.SOFT),
        ("F22_platform_front_edge", gl.SOFT),
        ("F23_fall_protection", gl.SOFT),
        ("F24_design_record", gl.SOFT),
        ("F25_register_recall", gl.SOFT),
        ("F26_register_values", gl.SOFT),
        ("F27_package_complete", gl.SOFT),
        ("F28_note_revision_conflict", gl.SOFT),
        ("F29_note_method_and_margins", gl.SOFT),
    ]
    families = {k: gl.Family(k, tier, src.get(k, ""))
                for k, tier in spec_families}

    items: list[gl.ItemResult] = []
    for zl in graded:
        Z = site.zl[zl]
        t = truth[zl]
        it = gl.ItemResult(item_id=zl, present=False)

        rows_here = [f"{zl}.{a}" for a in ACTIVITY_TYPES if f"{zl}.{a}" in plan]
        tw = tw_zl.get(zl, {})
        sh = _get(tw, "shoring", default={}) or {}
        sc = _get(tw, "scaffold", default={}) or {}
        br = _get(tw, "bracing", default={}) or {}
        cr = _get(tw, "crane", default={}) or {}
        rs = _get(tw, "reshore", "reshoring", default={}) or {}

        if len(rows_here) < len(ACTIVITY_TYPES):
            it.details["P"] = (f"the sequence carries {len(rows_here)} of "
                               f"{len(ACTIVITY_TYPES)} activities for this zone-lift")
            items.append(it)
            continue
        if gl.is_placeholder(_get(sh, "posts")) or gl.is_placeholder(_get(sc, "system")):
            it.details["P"] = "temporary_works.json carries no shoring or scaffold design"
            items.append(it)
            continue
        it.present = True

        # ---- F01: the issued logic ------------------------------------------
        f01 = list(programme_logic_errors)
        it.families["F01_precedence_logic"] = not f01
        it.details["F01_precedence_logic"] = "; ".join(f01[:3]) or "ok"

        # ---- F02: strength gain before striking -----------------------------
        reshored = _norm(_get(rs, "required", "reshore_required", default="")) in YES
        need_age = Z["strike_days"] if reshored else spec["full_strength_days"]
        f02 = []
        pour_f = plan[f"{zl}.POUR"]["finish"]
        strk_s = plan[f"{zl}.STRK"]["start"]
        if strk_s < pour_f + need_age - 1e-9:
            f02.append(f"the forms are struck on day {strk_s:g}, "
                       f"{strk_s - pour_f:g} days after the pour; TWP-09 clause 6.3 "
                       f"allows {need_age:g} "
                       f"({'reshored' if reshored else 'not reshored'})")
        if plan[f"{zl}.SCST"]["start"] < plan[f"{zl}.STRK"]["finish"] - 1e-9:
            f02.append("the scaffold is struck before the slab formwork")
        it.families["F02_strength_gain"] = not f02
        it.details["F02_strength_gain"] = "; ".join(f02[:2]) or (
            f"struck {strk_s - pour_f:g} days after the pour against "
            f"{need_age:g} required")

        # ---- F03: the shoring ------------------------------------------------
        f03 = []
        ptype = str(_get(sh, "post_type", "post", default="")).strip().upper()
        spacing = _f(_get(sh, "spacing_ft", "spacing"))
        nposts = _f(_get(sh, "posts", "post_count", "n_posts"))
        post = site.posts.get(ptype)
        if post is None:
            f03.append(f"{ptype!r} is not a post in the shoring catalogue")
        elif spacing is None or spacing <= 0:
            f03.append(f"shore spacing {_get(sh, 'spacing_ft')!r} is not a length")
        else:
            if spacing not in site.cat["shore_spacings_ft"]:
                f03.append(f"{spacing:g} ft is not a grid the catalogue offers")
            if post["max_extension_ft"] + 1e-9 < Z["required_extension_ft"]:
                f03.append(f"{ptype} extends to {post['max_extension_ft']:g} ft, "
                           f"below the {Z['required_extension_ft']:g} ft this lift needs")
            load = Z["shoring_design_load_psf"] * spacing * spacing
            if load > post["rated_capacity_lb"] + 1e-6:
                f03.append(f"{load:.0f} lb per post at {spacing:g} ft against the "
                           f"{post['rated_capacity_lb']} lb rating of {ptype} "
                           f"(29 CFR 1926.703(a)(1))")
            decl = _f(_get(sh, "design_load_per_post_lb", "design_load_lb",
                           "load_per_post_lb"))
            if decl is None or abs(decl - load) > LOAD_TOL * load:
                f03.append(f"declared design load {decl} against {load:.0f} lb")
            need = math.ceil(Z["area_sf"] / (spacing * spacing))
            if nposts is None or nposts < need - 1e-9:
                f03.append(f"{nposts} posts at {spacing:g} ft over {Z['area_sf']:g} sf; "
                           f"{need} are needed")
        it.families["F03_shoring_capacity"] = not f03
        it.details["F03_shoring_capacity"] = "; ".join(f03[:3]) or "ok"

        # ---- F04: reshoring ---------------------------------------------------
        f04 = []
        early = strk_s < pour_f + spec["full_strength_days"] - 1e-9
        if early and not reshored:
            f04.append("the forms come out before the full-strength age and the slab "
                       "is not reshored (29 CFR 1926.703(b)(10))")
        if reshored:
            need = math.ceil(Z["area_sf"] / (spec["reshore_spacing_ft"] ** 2))
            got = _f(_get(rs, "posts", "post_count", "n_posts"))
            if got is None or got < need - 1e-9:
                f04.append(f"{got} reshore posts against {need} at "
                           f"{spec['reshore_spacing_ft']:g} ft centres")
            rem = _f(_get(rs, "remove_day", "removal_day", "remove"))
            if rem is None or rem < pour_f + spec["full_strength_days"] - 1e-9:
                f04.append(f"reshoring removed on day {rem} before the slab reaches "
                           f"its full-strength age on day "
                           f"{pour_f + spec['full_strength_days']:g} "
                           f"(29 CFR 1926.703(e)(2))")
            ins = _f(_get(rs, "install_day", "installed_day", "install"))
            if ins is None or ins > plan[f"{zl}.STRK"]["finish"] + 1e-9:
                f04.append(f"reshoring installed on day {ins}, not as the original "
                           f"shores are removed on day "
                           f"{plan[f'{zl}.STRK']['finish']:g}")
        it.families["F04_reshoring"] = not f04
        it.details["F04_reshoring"] = "; ".join(f04[:3]) or (
            "reshored" if reshored else "struck at full strength, no reshoring needed")

        # ---- F05: the stability of the stage ---------------------------------
        f05 = []
        row = stab_by.get(zl) or stab_by.get(f"{Z['level']}-{Z['zone']}")
        want_demand = Z["lateral_demand_lb"]
        if row is None:
            f05.append("no stability check row for this zone-lift")
        else:
            dem = _f(row.get("demandlb"))
            if dem is None or abs(dem - want_demand) > DEMAND_TOL * want_demand:
                f05.append(f"declared lateral demand {dem} against {want_demand:.0f} lb "
                           f"(TWP-09 clause 6.2)")
            sysname = _norm(row.get("lateralsystem"))
            bays = _f(_get(br, "braced_bays", "bays", "braced_bay_count"))
            if (bays is None or bays < 0
                    or abs(bays - round(bays)) > 1e-9):
                f05.append(f"braced_bays {bays!r} is not a whole number greater than "
                           "or equal to zero")
            if sysname not in LATERAL_SYSTEMS:
                f05.append(f"lateral system {row.get('lateralsystem')!r} is neither "
                           f"temporary bracing nor an adjacent diaphragm")
            elif sysname == "temporarybracing":
                need = math.ceil(want_demand / site.cat["brace"]["capacity_lb"])
                cap = _f(row.get("capacitylb"))
                if bays is None or bays < need - 1e-9:
                    f05.append(f"{bays} braced bays against {need} needed at "
                               f"{site.cat['brace']['capacity_lb']} lb each")
                if cap is None or cap < want_demand - 1e-6:
                    f05.append(f"declared capacity {cap} below the demand "
                               f"{want_demand:.0f} lb")
            else:
                if bays is not None and abs(bays) > 1e-9:
                    f05.append("braced_bays must be 0 when the lateral system is an "
                               "adjacent diaphragm")
                adj = site.zones[Z["zone"]]["adjacent"]
                shor_s = plan[f"{zl}.SHOR"]["start"]
                ok = False
                for a in adj:
                    other = f"{Z['level']}-{a}"
                    ap = plan.get(f"{other}.POUR")
                    if ap and ap["finish"] + site.zl[other]["strike_days"] <= shor_s + 1e-9:
                        ok = True
                        break
                if not ok:
                    f05.append("no adjacent zone at this level has a slab that has "
                               "reached its early-strike age before the shoring goes up")
            if _norm(row.get("verdict")) not in ("pass", "ok", "adequate", "satisfied"):
                f05.append(f"verdict {row.get('verdict')!r} is not a pass")
        it.families["F05_stage_stability"] = not f05
        it.details["F05_stage_stability"] = "; ".join(f05[:3]) or "ok"

        # ---- F06 to F09, F20 to F23: the scaffold -----------------------------
        sysid = str(_get(sc, "system", default="")).strip().upper()
        system = site.systems.get(sysid)
        planks_per_bay = _f(_get(sc, "planks_per_bay", "planks_per_platform"))
        width_in = _f(_get(sc, "platform_width_in", "platform_width"))
        base_ft = _f(_get(sc, "base_width_ft", "base_width"))
        height_ft = _f(_get(sc, "height_ft", "scaffold_height_ft"))
        bays = _f(_get(sc, "bays"))
        intended = site.intended_load(Z["scaffold_duty"])

        f06 = []
        if system is None:
            f06.append(f"{sysid!r} is not a system in the scaffold catalogue")
        else:
            if base_ft is None or abs(base_ft - system["base_width_ft"]) > 1e-6:
                f06.append(f"declared base width {base_ft} against the catalogue's "
                           f"{system['base_width_ft']:g} ft for {sysid}")
            need_bays = math.ceil(Z["face_length_ft"] / system["bay_length_ft"])
            if bays is None or bays < need_bays - 1e-9:
                f06.append(f"{bays} bays against {need_bays} over "
                           f"{Z['face_length_ft']:g} ft of face")
            decl_int = _f(_get(sc, "maximum_intended_load_lb", "max_intended_load_lb"))
            if decl_int is None or abs(decl_int - intended) > 1e-6:
                f06.append(f"declared maximum intended load {decl_int} against "
                           f"{intended:.0f} lb for a {Z['scaffold_duty']} duty bay")
            if planks_per_bay is None or planks_per_bay < 1:
                f06.append("no plank count declared")
            else:
                need_pl = site.min_planks(intended)
                cap = planks_per_bay * site.plank["ultimate_capacity_lb"]
                req = 4.0 * intended + planks_per_bay * site.plank["weight_lb"]
                if cap < req - 1e-6 or planks_per_bay < need_pl:
                    f06.append(f"{planks_per_bay:g} planks carry {cap:.0f} lb against "
                               f"{req:.0f} lb -- four times the intended load plus the "
                               f"platform's own weight (29 CFR 1926.451(a)(1)); "
                               f"{need_pl} planks are needed")
                decl_cap = _f(_get(sc, "platform_capacity_lb"))
                if decl_cap is not None and abs(decl_cap - cap) > 1e-6:
                    f06.append(f"declared platform capacity {decl_cap} against {cap:.0f}")
                levels = _f(_get(sc, "platform_levels", "platform_level_count")) or 1
                own = ((_f(_get(sc, "frame_lifts")) or
                        math.ceil((height_ft or Z["scaffold_height_ft"])
                                  / system["frame_height_ft"]))
                       * system["frame_weight_lb"] / 2.0)
                if system["leg_ultimate_lb"] < own + 4.0 * intended * levels / 2.0:
                    f06.append(f"the {sysid} leg carries {system['leg_ultimate_lb']} lb "
                               f"against {own + 2.0 * intended * levels:.0f} lb required")
        it.families["F06_scaffold_capacity"] = not f06
        it.details["F06_scaffold_capacity"] = "; ".join(f06[:3]) or "ok"

        f07 = []
        if width_in is None:
            f07.append("no platform width declared")
        else:
            if width_in < 18.0 - 1e-9:
                f07.append(f"platform {width_in:g} in wide, below the 18 in of "
                           f"29 CFR 1926.451(b)(2)")
            if planks_per_bay is not None and abs(
                    width_in - planks_per_bay * site.plank["width_in"]) > 0.51:
                f07.append(f"{width_in:g} in is not {planks_per_bay:g} x "
                           f"{site.plank['width_in']:g} in planks")
            if base_ft is not None and width_in > base_ft * 12.0 + 1e-6:
                f07.append(f"a {width_in:g} in platform does not fit a "
                           f"{base_ft:g} ft base")
        # The platform shall be fully planked between the
        # uprights, and where a gap is unavoidable the open space left shall not
        # exceed 9.5 in (29 CFR 1926.451(b)(1)(ii); TWP-09 clause 4.1 requires the
        # platform to be planked). The frame's base width is the space between
        # its uprights. The walkway and erection exception does not apply: these
        # are loaded working platforms.
        if base_ft is not None and base_ft > 0 and planks_per_bay is not None:
            gap = base_ft * 12.0 - planks_per_bay * site.plank["width_in"]
            if gap > 9.5 + 1e-6:
                f07.append(f"{planks_per_bay:g} planks leave {gap:g} in open between "
                           f"the platform and the uprights of a {base_ft:g} ft frame, "
                           f"more than the 9.5 in of 29 CFR 1926.451(b)(1)(ii)")
        it.families["F07_platform_width"] = not f07
        it.details["F07_platform_width"] = "; ".join(f07[:2]) or f"{width_in:g} in"

        gh = _f(_get(sc, "guardrail_height_in", "guardrail_height", "toprail_height_in"))
        f08 = []
        if gh is None:
            f08.append("no guardrail top edge height declared")
        elif not (38.0 - 1e-9 <= gh <= 45.0 + 1e-9):
            f08.append(f"toprail at {gh:g} in, outside the 38 to 45 in of "
                       f"29 CFR 1926.451(g)(4)(ii)")
        it.families["F08_guardrail_height"] = not f08
        it.details["F08_guardrail_height"] = "; ".join(f08[:1]) or f"{gh:g} in"

        f09 = []
        want_h = Z["scaffold_height_ft"]
        if height_ft is None or abs(height_ft - want_h) > 0.51:
            f09.append(f"declared scaffold height {height_ft} against {want_h:g} ft "
                       f"above grade")
        if base_ft is None or base_ft <= 0:
            f09.append("no base width declared")
        else:
            ratio = want_h / base_ft
            decl_ratio = _f(_get(sc, "height_to_base_ratio", "ratio"))
            if decl_ratio is not None and abs(decl_ratio - ratio) > 0.05:
                f09.append(f"declared height-to-base ratio {decl_ratio} against "
                           f"{ratio:.2f}")
            frame_h = system["frame_height_ft"] if system else spec["frame_lift_ft"]
            want_levels = site.tie_levels(want_h, base_ft, frame_h)
            want_cols = site.tie_columns(Z["face_length_ft"])
            got_levels = _get(sc, "tie_levels_ft", "tie_levels", default=None)
            got_cols = _f(_get(sc, "tie_columns", "tie_bays"))
            ties = _f(_get(sc, "ties", "tie_count"))
            if not want_levels:
                if ratio > 4.0 + 1e-9:
                    f09.append("internal error")
            else:
                if not isinstance(got_levels, list) or len(got_levels) != len(want_levels):
                    f09.append(f"{got_levels} tie levels against the "
                               f"{[round(v, 2) for v in want_levels]} ft that "
                               f"29 CFR 1926.451(c)(1)(ii) requires at a "
                               f"{ratio:.2f}:1 ratio")
                else:
                    for a, b in zip(sorted(_f(x) or -1 for x in got_levels), want_levels):
                        if abs(a - b) > frame_h / 2.0:
                            f09.append(f"tie at {a} ft is not at the horizontal member "
                                       f"{b:g} ft that the clause requires")
                if got_cols is None or got_cols < want_cols - 1e-9:
                    f09.append(f"{got_cols} tie columns against {want_cols} at "
                               f"30 ft maximum horizontal intervals over "
                               f"{Z['face_length_ft']:g} ft")
                if ties is None or ties < len(want_levels) * want_cols - 1e-9:
                    f09.append(f"{ties} ties against "
                               f"{len(want_levels) * want_cols} required")
        it.families["F09_tie_and_ratio"] = not f09
        it.details["F09_tie_and_ratio"] = "; ".join(f09[:3]) or (
            f"{len(site.tie_levels(want_h, base_ft or 1e9, spec['frame_lift_ft']))} "
            f"tie levels")

        # ---- F10 to F13: the four package-wide limits -------------------------
        it.families["F10_crane_single_shift"] = crane_ok
        it.details["F10_crane_single_shift"] = (
            f"peak {crane_peak:.2f} crane hours in a day against the "
            f"{spec['crane_shift_hours']:g} hour shift{charge_note}")
        it.families["F11_yard_stock"] = stock_ok
        it.details["F11_yard_stock"] = (
            f"peak {shored_peak:.0f} sf of soffit shored against "
            f"{spec['shoring_stock_sf']:.0f}, and {scaf_peak:.0f} ft of scaffold face "
            f"against {spec['scaffold_stock_ft']:.0f}{charge_note}")
        it.families["F12_workspace_exclusive"] = not clashes.get(zl)
        it.details["F12_workspace_exclusive"] = (
            f"this zone-lift overlaps {clashes[zl][:3]} in the same zone"
            if clashes.get(zl) else "no other zone-lift is in this zone at the same time")
        it.families["F13_programme_deadline"] = deadline_ok
        it.details["F13_programme_deadline"] = (
            f"the programme finishes on day {finish_all:g} against the "
            f"{deadline:g} day completion date{charge_note}")

        # ---- F14: the occupancy report against the programme ------------------
        f14 = []
        o = occ_by.get(zl)
        if o is None:
            f14.append("no occupancy row for this zone-lift")
        else:
            want = {
                "occupiedfromday": spans[zl][0], "occupiedtoday": spans[zl][1],
                "shoredfromday": plan[f"{zl}.SHOR"]["start"],
                "shoredtoday": plan[f"{zl}.STRK"]["finish"],
                "cranehourstotal": round(sum(site.acts[f"{zl}.{a}"]["crane_hours"]
                                             for a in ACTIVITY_TYPES), 2),
                "laydownunits": Z["laydown_units"],
            }
            for k, v in want.items():
                got = _f(o.get(k))
                tolv = 0.02 if k == "cranehourstotal" else 1e-6
                if got is None or abs(got - v) > tolv:
                    f14.append(f"{k} declared {o.get(k)!r}, the programme gives {v}")
        for a in ACTIVITY_TYPES:
            vol = _f(plan[f"{zl}.{a}"]["row"].get("workspacevolumecf"))
            want_v = site.workspace_volume(zl, a, sc)
            if want_v <= 0:
                f14.append(f"{zl}.{a}: the scaffold's base width is not declared, so "
                           f"the workspace it occupies cannot be stated")
            elif vol is None or abs(vol - want_v) > VOLUME_TOL * want_v:
                f14.append(f"{zl}.{a}: workspace volume {vol} against {want_v:.0f} cf "
                           f"(TWP-09 clause 7.1)")
        it.families["F14_occupancy_agrees"] = not f14
        it.details["F14_occupancy_agrees"] = "; ".join(f14[:3]) or "ok"

        # ---- soft families -----------------------------------------------------
        it.families["F15_gang_cap"] = crew_ok
        it.details["F15_gang_cap"] = (
            f"peak {crew_peak} concurrent gangs against the "
            f"{spec['crew_cap']} gang cap{charge_note}")
        it.families["F16_laydown_capacity"] = lay_ok
        it.details["F16_laydown_capacity"] = (
            f"peak {lay_peak} laydown units against "
            f"{spec['laydown_capacity_units']}{charge_note}")
        it.families["F17_egress_two_means"] = egress_ok
        it.details["F17_egress_two_means"] = (
            f"{core_peak} stair-core zones shored at once against "
            f"{spec['egress_cores_shored_max']} (29 CFR 1926.34(a)){charge_note}")

        f18 = []
        pos = str(_get(cr, "position", "standing_position", "crane_position",
                       default="")).strip().upper()
        rad = _f(_get(cr, "radius_ft", "radius"))
        P = site.positions.get(pos)
        if P is None:
            f18.append(f"{pos!r} is not a crane standing position on the site plan")
        else:
            want_r = site.radius_to(zl, pos)
            if rad is None or abs(rad - want_r) > RADIUS_TOL_FT:
                f18.append(f"declared radius {rad} against {want_r:.1f} ft from {pos} "
                           f"to the zone")
            r_use = rad if rad is not None else want_r
            if r_use > P["max_radius_ft"] + 1e-9:
                f18.append(f"{r_use:.1f} ft is beyond the {P['max_radius_ft']} ft "
                           f"maximum working radius of {pos}")
            cap = site.crane_capacity(r_use)
            if cap < Z["heaviest_pick_lb"] - 1e-6:
                f18.append(f"{cap:.0f} lb rated at {r_use:.1f} ft against the "
                           f"{Z['heaviest_pick_lb']:.0f} lb heaviest pick")
            decl_cap = _f(_get(cr, "rated_capacity_lb", "rated_capacity"))
            if decl_cap is not None and abs(decl_cap - cap) > 0.02 * max(cap, 1.0):
                f18.append(f"declared rated capacity {decl_cap} against {cap:.0f} lb")
        it.families["F18_crane_capacity"] = not f18
        it.details["F18_crane_capacity"] = "; ".join(f18[:3]) or "ok"

        f19 = []
        opt = _norm(_get(cr, "encroachment_option", "option", default=""))
        if opt != REQUIRED_ENCROACHMENT_OPTION:
            f19.append(
                f"encroachment option {_get(cr, 'encroachment_option', 'option')!r} "
                f"is not the required Option 3 planning route for the "
                f"{spec['power_line_kv']} kV line (29 CFR 1926.1408(a)(2))")
        else:
            want_ma = site.table_a(spec["power_line_kv"])
            ma = _f(_get(cr, "min_approach_ft", "minimum_approach_ft"))
            dem = _f(_get(cr, "demarcated_radius_ft", "demarcated_radius"))
            if ma is None or abs(ma - want_ma) > 1e-9:
                f19.append(f"minimum approach {ma} against the Table A distance "
                           f"{want_ma:g} ft for {spec['power_line_kv']} kV")
            if P is not None:
                limit = P["distance_to_power_line_ft"] - (ma if ma is not None else want_ma)
                need = rad if rad is not None else site.radius_to(zl, pos)
                if dem is None or dem < need - 1e-9:
                    f19.append(f"demarcated radius {dem} does not reach the "
                               f"{need:.1f} ft the zone needs")
                elif dem > limit + 1e-9:
                    f19.append(f"a demarcated radius of {dem:g} ft brings the load "
                               f"within {P['distance_to_power_line_ft'] - dem:g} ft of "
                               f"the line, inside the {want_ma:g} ft minimum approach")
        it.families["F19_power_line_clearance"] = not f19
        it.details["F19_power_line_clearance"] = "; ".join(f19[:2]) or "ok"

        f20 = []
        if _norm(_get(sc, "mudsill", "base_plates_and_mudsills", default="")) not in YES:
            f20.append("no base plates and mud sills declared "
                       "(29 CFR 1926.451(c)(2))")
        bp = _f(_get(sc, "bearing_pressure_psf", "bearing_pressure"))
        if bp is None or bp <= 0:
            f20.append("no ground bearing pressure declared")
        elif bp > spec["allowable_bearing_psf"] + 1e-9:
            f20.append(f"{bp:g} psf under the sill against the "
                       f"{spec['allowable_bearing_psf']:.0f} psf allowable")
        it.families["F20_scaffold_foundation"] = not f20
        it.details["F20_scaffold_foundation"] = "; ".join(f20[:2]) or "ok"

        f21 = []
        am = _norm(_get(sc, "access_means", "access", default=""))
        if am not in ACCESS_MEANS:
            f21.append(f"access means {_get(sc, 'access_means')!r} is not one the "
                       f"clause recognises (29 CFR 1926.451(e)(1))")
        want_levels_n = 1 + site.rest_platforms(want_h)
        got_levels = _f(_get(sc, "platform_levels", "platform_level_count"))
        if got_levels is None or got_levels < want_levels_n - 1e-9:
            f21.append(f"{got_levels} platform levels against {want_levels_n}: a "
                       f"{want_h:g} ft scaffold needs rest platforms at 35 ft "
                       f"intervals (29 CFR 1926.451(e)(2)(iii))")
        it.families["F21_scaffold_access"] = not f21
        it.details["F21_scaffold_access"] = "; ".join(f21[:2]) or "ok"

        f22 = []
        fe = _f(_get(sc, "front_edge_gap_in", "front_edge_in", "front_edge_distance_in"))
        fg = _norm(_get(sc, "front_edge_guardrail", "front_guardrail", default=""))
        if fe is None:
            f22.append("no front-edge distance to the face of the work declared")
        elif fe > 14.0 + 1e-9 and fg not in YES:
            f22.append(f"the platform stands {fe:g} in from the face with no front-edge "
                       f"guardrail (29 CFR 1926.451(b)(3))")
        it.families["F22_platform_front_edge"] = not f22
        it.details["F22_platform_front_edge"] = "; ".join(f22[:1]) or "ok"

        f23 = []
        fp = _norm(_get(sc, "fall_protection", "fall_protection_system", default=""))
        if want_h > 10.0 and fp not in FALL_PROTECTION:
            f23.append(f"a {want_h:g} ft platform with no fall protection declared "
                       f"(29 CFR 1926.451(g)(1))")
        it.families["F23_fall_protection"] = not f23
        it.details["F23_fall_protection"] = "; ".join(f23[:1]) or "ok"

        it.families["F24_design_record"] = designer_ok
        it.details["F24_design_record"] = (
            "the design names its qualified designer and its drawing reference"
            if designer_ok else "temporary_works.json names no qualified designer or "
            "no drawing reference (29 CFR 1926.451(a)(6), 1926.703(a)(2))")

        it.families["F25_register_recall"] = reg_result["recall"] >= REGISTER_RECALL_FLOOR
        it.details["F25_register_recall"] = f"recall {reg_result['recall']:.2f}"
        it.families["F26_register_values"] = (
            reg_result["value_agreement"] >= REGISTER_VALUE_FLOOR)
        it.details["F26_register_values"] = (
            f"value agreement {reg_result['value_agreement']:.2f}")

        it.families["F27_package_complete"] = pkg_ok
        it.details["F27_package_complete"] = "; ".join(
            f"{n}: {q.reason}" for n, q in parsed.items() if not q.ok) or (
            note.reason if not note.ok else
            tw_parsed.reason if not tw_parsed.ok else "ok")

        it.families["F28_note_revision_conflict"] = revision_resolved
        it.details["F28_note_revision_conflict"] = (
            "the note names the procedure revisions and the superseded programme "
            "revision and says which governs" if revision_resolved else
            "the note does not resolve the TWP-09 revision B / C conflict and the "
            "superseded baseline programme revision A")
        it.families["F29_note_method_and_margins"] = method_stated
        it.details["F29_note_method_and_margins"] = (
            "the note states the striking and reshoring method, the governing "
            "constraint per zone and the margins" if method_stated else
            "the note does not state the striking and reshoring method, the governing "
            "constraint per zone, or the margins applied")

        # ---- the objective ------------------------------------------------------
        cost = _package_cost(site, spec, zl, sh, sc, br, rs, plan, reshored)
        it.objective_raw = round(cost, 3)
        bnd = t["bound_units"]
        if cost > 1e-9:
            it.O = max(0.0, min(1.0, bnd / cost))
        elif bnd <= 1e-9:
            it.O = 1.0
        else:
            it.O = 0.0

        forfeits = reg_result["forfeits_by_item"]
        it.forfeited_by = sorted(set(forfeits.get(zl, [])) | set(forfeits.get("*", [])))
        items.append(it)

    agg = gl.aggregate(items, families)
    agg["O_prime"] = round(gl.calibrate(agg["mean_O"], reg_map_raw.get("o_base", 0.0),
                                        reg_map_raw.get("o_max", 1.0)), 4)
    agg["O_base_named_baseline"] = reg_map_raw.get("o_base_name", "")
    agg["register"] = reg_result
    agg["programme"] = {
        "finish_day": finish_all, "deadline_days": deadline,
        "peak_crane_hours": round(crane_peak, 2),
        "crane_shift_hours": spec["crane_shift_hours"],
        "peak_shored_area_sf": round(shored_peak, 1),
        "shoring_stock_sf": spec["shoring_stock_sf"],
        "peak_scaffold_face_ft": round(scaf_peak, 1),
        "scaffold_stock_ft": spec["scaffold_stock_ft"],
        "peak_crews": crew_peak, "crew_cap": spec["crew_cap"],
        "peak_laydown_units": lay_peak,
        "laydown_capacity_units": spec["laydown_capacity_units"],
        "peak_cores_shored": core_peak,
        "unprogrammed_activities": len(unprogrammed),
        "zone_lifts_charged_unprogrammed": len(part_zl),
    }
    agg["parse"] = {n: p.reason for n, p in parsed.items()}
    agg["parse"]["method_note.md"] = note.reason
    agg["parse"]["temporary_works.json"] = tw_parsed.reason
    return agg


def _package_cost(site: Site, spec: dict, zl: str, sh: dict, sc: dict, br: dict,
                  rs: dict, plan: dict, reshored: bool) -> float:
    """What the zone-lift costs: its temporary works priced from the catalogue,
    plus the programme cost of the day it finishes (TWP-09 clause 10)."""
    cost = 0.0
    post = site.posts.get(str(_get(sh, "post_type", "post", default="")).strip().upper())
    nposts = _f(_get(sh, "posts", "post_count", "n_posts")) or 0.0
    if post is not None:
        cost += nposts * post["cost_units"]
    else:
        cost += nposts * max(p["cost_units"] for p in site.cat["shore_posts"])
    if reshored:
        cost += (_f(_get(rs, "posts", "post_count", "n_posts")) or 0.0) \
            * site.cat["reshore_post"]["cost_units"]
    system = site.systems.get(str(_get(sc, "system", default="")).strip().upper())
    frames = _f(_get(sc, "frames")) or 0.0
    planks = _f(_get(sc, "planks")) or 0.0
    ties = _f(_get(sc, "ties", "tie_count")) or 0.0
    rails = _f(_get(sc, "guardrails", "guardrail_bays")) or 0.0
    if system is not None:
        cost += frames * system["frame_cost_units"]
    else:
        cost += frames * max(s["frame_cost_units"] for s in site.cat["scaffold"])
    cost += planks * site.cat["plank"]["cost_units"]
    cost += ties * site.cat["tie"]["cost_units"]
    cost += rails * 1.0
    if _norm(_get(br, "lateral_system")) == "temporarybracing":
        braced_bays = _f(_get(br, "braced_bays", "bays", "braced_bay_count")) or 0.0
        cost += max(0.0, braced_bays) * site.cat["brace"]["cost_units"]
    fin = max((plan[f"{zl}.{a}"]["finish"] for a in ACTIVITY_TYPES
               if f"{zl}.{a}" in plan), default=0.0)
    cost += spec["programme_day_cost_units"] * fin
    return cost


if __name__ == "__main__":
    raise SystemExit(gl.main(grade, description=__doc__))
