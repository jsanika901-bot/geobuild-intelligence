#!/usr/bin/env python3
"""electrical / lv_cable_sizing - grading entrypoint.

Usage: {python} verification/run_grade.py <submission.zip> --metrics-out metrics.json
                                          [--artifacts-out artifacts.json] [--no-judge]
Env:   ELECTRICAL_SPLIT = heldout (default) | dev

Pure function of (pristine truth, submitted files) - no candidate code is executed; bounded
reads, degenerate inputs score 0 and never crash; the held-out circuits are never fed back;
metrics with combined_score + exec_status on every exit path; tiered families with a gated
objective; register scored via register_map.json; program checks first, a three-item
quote-bound judge last; `beats_certified_bound` is the tripwire for a package cheaper than the
certified relaxation bound, which would mean the bound is wrong.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GRADING = HERE.parent
sys.path.insert(0, str(GRADING))

ZIP_MAX_BYTES = 25 * 1024 * 1024
ZIP_MAX_FILES = 200
DELIVERABLES = {"schedule": "wire_schedule.csv", "sheet": "E-621_wire_schedule.dxf",
                "book": "calc_book.xlsx", "register": "constraint_register.xlsx",
                "basis": "design_basis.md"}


def extract(candidate: Path, work: Path) -> dict:
    out = {k: None for k in DELIVERABLES}
    out["note"] = ""
    dest = work / "sub"
    try:
        if candidate.is_dir():
            shutil.copytree(candidate, dest)
        else:
            if candidate.stat().st_size > ZIP_MAX_BYTES:
                out["note"] = "zip too large"
                return out
            with zipfile.ZipFile(candidate) as z:
                infos = [i for i in z.infolist() if not i.is_dir()]
                if len(infos) > ZIP_MAX_FILES or sum(i.file_size for i in infos) > 4 * ZIP_MAX_BYTES:
                    out["note"] = "zip too many files / too large uncompressed"
                    return out
                dest.mkdir()
                for i in infos:
                    name = i.filename.replace("\\", "/")
                    if name.startswith("/") or ".." in name.split("/"):
                        continue
                    target = dest / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(i) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
    except Exception as e:  # noqa: BLE001
        out["note"] = f"not a valid submission: {type(e).__name__}"
        return out
    for key, fname in DELIVERABLES.items():
        hits = sorted(dest.rglob(fname), key=lambda p: len(p.parts))
        if not hits:                      # accept a differently-cased or -suffixed name
            stem = Path(fname).stem.lower()
            ext = Path(fname).suffix.lower()
            hits = sorted([p for p in dest.rglob("*" + ext)
                           if stem.split("_")[-1] in p.stem.lower()],
                          key=lambda p: len(p.parts))
        if hits:
            out[key] = hits[0]
    if out["book"] is None:               # a calc_book.json is read in place of the workbook, and S02 says so
        hits = sorted(dest.rglob("*.json"), key=lambda p: len(p.parts))
        hits = [p for p in hits if "book" in p.stem.lower()]
        if hits:
            out["book"] = hits[0]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate")
    ap.add_argument("--metrics-out", default="metrics.json")
    ap.add_argument("--artifacts-out", default=None)
    ap.add_argument("--no-judge", action="store_true")
    a = ap.parse_args()
    split = os.environ.get("ELECTRICAL_SPLIT", "heldout")
    if split not in ("heldout", "dev"):
        split = "heldout"
    metrics = {"combined_score": 0.0, "valid": 0.0, "split": split, "exec_status": "ERR_GRADE"}
    artifacts = {}
    work = Path(tempfile.mkdtemp(prefix="lvcable_grade_"))
    try:
        import basis_check as B
        import cable_check as C
        import dxf_check as D
        import parse as P
        from judge import judge_families, judge_package
        from register_check import check_register
        from scoring import (ALL_FAMILIES, HARD_FAMILIES, N_FAMILIES, PKG_FAMILIES,
                             ROW_FAMILIES, item_score)

        truth = json.loads((GRADING / "data" / "truth.json").read_text())
        optimum = json.loads((GRADING / "data" / "optimum.json").read_text())
        cal_p = GRADING / "data" / "o_calibration.json"
        o_cal = json.loads(cal_p.read_text()) if cal_p.exists() else None

        # what an omitted circuit is charged: the naive baseline's cost for it
        truth["missing_circuit_charge_usd"] = optimum.get("missing_circuit_charge_usd", {})
        files = extract(Path(a.candidate), work)
        sched, s_note = P.read_schedule(files["schedule"])
        book, b_note = P.read_calc_book(files["book"])
        basis_md = Path(files["basis"]).read_text(encoding="utf-8", errors="replace") \
            if files["basis"] else ""
        dxf_facts = D.check(files["sheet"], sched, truth)
        res = C.check(sched, book, truth, dxf_facts)
        cost = res["cost"]

        basis, basis_note = B.extract_block(basis_md)
        d2, d2_note = B.check_d2(basis, truth)
        pkg = dict(res["package"])
        pkg["D1"] = B.check_d1(basis, truth)
        pkg["D2"] = d2
        pkg["D3"] = B.check_d3(basis, cost)
        pkg["D4"] = B.check_d4(basis, res["choices"], truth)
        pkg["F23"], f23_note = B.check_f23(basis, truth)
        judge_res = {"status": "skipped", "verdicts": {}}
        if not a.no_judge:
            judge_res = judge_package(basis_md)
        pkg.update(judge_families(judge_res, truth))
        register = check_register(files["register"], N_FAMILIES, HARD_FAMILIES, ALL_FAMILIES)

        O_pkg = 0.0
        if cost and cost["total_usd"] > 0:
            O_pkg = min(1.0, optimum["bound_usd"] / cost["total_usd"])

        per = []
        for tag in truth["splits"][split]:
            row = res["rows"].get(tag, {"P": False, "families": {f: False for f in ROW_FAMILIES}})
            fams = dict(row["families"])
            assert set(fams) == set(ROW_FAMILIES), sorted(set(ROW_FAMILIES) ^ set(fams))
            r = item_score(fams, pkg, register, bool(row["P"]) and bool(sched), O_pkg, o_cal)
            r["item"] = tag
            per.append(r)
        n = len(per)
        mean = lambda k: float(sum(p[k] for p in per) / n)  # noqa: E731
        fam_rate = {}
        for p in per:
            for f, ok in p["families"].items():
                fam_rate[f] = fam_rate.get(f, 0.0) + (1.0 if ok else 0.0) / n
        metrics = {"combined_score": mean("score"), "valid": 1.0, "split": split,
                   "n_items": float(n), "mean_p": mean("p"),
                   "mean_p_squared": float(sum(p["p"] ** 2 for p in per) / n),
                   "parseable_rate": mean("P"), "hard_pass_rate": mean("G"),
                   "full_compliance_rate": mean("A"),
                   "mean_objective": mean("O"), "mean_objective_prime": mean("O_prime"),
                   "mean_gated_objective": float(sum(p["G"] * p["O"] for p in per) / n),
                   "package_total_usd": float(cost["total_usd"]) if cost else 0.0,
                   "certified_bound_usd": float(optimum["bound_usd"]),
                   "reference_cost_usd": float(optimum["gold_cost_usd"]),
                   "naive_baseline_usd": float(optimum["naive_baseline_usd"]),
                   # TRIPWIRE.  O clips at 1 and O' at 1, so a package below the certified
                   # relaxation bound scores exactly what a package at the bound scores: the
                   # score can no longer reveal that the bound was beaten.  This flag can.  It
                   # fires only on an ADMISSIBLE package (some circuit cleared the hard gate).
                   "beats_certified_bound":
                       1.0 if (cost and mean("G") > 0.0
                               and 0.0 < float(cost["total_usd"])
                               < float(optimum["bound_usd"]) - 0.005) else 0.0,
                   "register_recall_hard": float(register.get("recall_hard", 0.0)),
                   "register_recall_all": float(register.get("recall_all", 0.0)),
                   "register_precision": float(register.get("precision", 0.0)),
                   "register_rows": float(register.get("n_rows", 0)),
                   "register_bad_rows": float(register.get("bad_rows", 0)),
                   "sheet_row_agreement": float(dxf_facts.get("row_agreement", 0.0)),
                   "judge_status": judge_res.get("status", "skipped"),
                   "exec_status": "ok"}
        artifacts = {"per_item": [{k: v for k, v in p.items() if k != "engineered"}
                                  for p in per],
                     "family_pass_rate": fam_rate, "package_families": pkg,
                     "cost": cost, "notes": res["notes"], "sum_od_in": res["sum_od_in"],
                     "distinct_sizes_over_1awg": res["distinct_sizes_over_1awg"],
                     "schedule_note": s_note, "book_note": b_note, "basis_note": basis_note,
                     "d2_note": d2_note, "f23_note": f23_note, "dxf": dxf_facts, "extract_note": files["note"],
                     "register": {k: v for k, v in register.items()
                                  if k not in ("matched", "requirement_hits")},
                     "register_matched": register.get("matched"),
                     "register_hits": register.get("requirement_hits"),
                     "judge": judge_res}
    except Exception as e:  # noqa: BLE001
        import traceback
        metrics["reason"] = f"{type(e).__name__}: {str(e)[:200]}"
        artifacts = {"error": metrics["reason"], "tb": traceback.format_exc()[-2500:]}
    finally:
        shutil.rmtree(work, ignore_errors=True)
    Path(a.metrics_out).write_text(json.dumps(metrics, indent=2) + "\n")
    if a.artifacts_out:
        Path(a.artifacts_out).write_text(json.dumps(artifacts, indent=2, default=str) + "\n")
    print(json.dumps(metrics))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
