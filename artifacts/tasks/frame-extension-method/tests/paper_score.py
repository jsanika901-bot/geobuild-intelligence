#!/usr/bin/env python3
# The final score for this task (0.4 p + 0.6 [h=1] O', see below), from its grader's own output: tests/test.sh runs this after the grader.


from __future__ import annotations

import json
import os
from pathlib import Path
from statistics import mean

FILES = ("verifier/grade.json", "verifier/reward.json", "verifier/reward.txt")
NEEDS_SUBMISSION = False

W_P2, W_G, W_A = 0.25, 0.50, 0.25
FAMILIES = (
    "F01_precedence_logic", "F02_strength_gain", "F03_shoring_capacity", "F04_reshoring",
    "F05_stage_stability", "F06_scaffold_capacity", "F07_platform_width",
    "F08_guardrail_height", "F09_tie_and_ratio", "F10_crane_single_shift", "F11_yard_stock",
    "F12_workspace_exclusive", "F13_programme_deadline", "F14_occupancy_agrees",
    "F15_gang_cap", "F16_laydown_capacity", "F17_egress_two_means", "F18_crane_capacity",
    "F19_power_line_clearance", "F20_scaffold_foundation", "F21_scaffold_access",
    "F22_platform_front_edge", "F23_fall_protection", "F24_design_record",
    "F25_register_recall", "F26_register_values", "F27_package_complete",
    "F28_note_revision_conflict", "F29_note_method_and_margins",
)
HARD = FAMILIES[:14]
N_ITEMS = 31
BOUND = {'L2-Z-A-S': 446.0, 'L2-Z-B-N': 670.0, 'L2-Z-B-S': 646.0, 'L2-Z-C-S': 466.0, 'L2-Z-D-N': 396.0, 'L2-Z-D-S': 386.0, 'L2-Z-E-S': 484.0, 'L2-Z-F-N': 499.0, 'L2-Z-F-S': 484.0, 'L2-Z-G-S': 558.0, 'L3-Z-A-N': 498.0, 'L3-Z-A-S': 488.0, 'L3-Z-B-S': 678.0, 'L3-Z-C-N': 513.0, 'L3-Z-C-S': 503.0, 'L3-Z-D-S': 503.0, 'L3-Z-E-N': 638.0, 'L3-Z-E-S': 623.0, 'L3-Z-F-S': 623.0, 'L3-Z-G-N': 735.0, 'L3-Z-G-S': 720.0, 'L4-Z-A-S': 596.0, 'L4-Z-B-N': 837.0, 'L4-Z-B-S': 810.0, 'L4-Z-C-S': 611.0, 'L4-Z-D-N': 621.0, 'L4-Z-D-S': 611.0, 'L4-Z-E-S': 747.0, 'L4-Z-F-N': 762.0, 'L4-Z-F-S': 747.0, 'L4-Z-G-S': 862.0}



# ------------------------------------------------ final scoring rule
# Each item scores  s = 0.4 p + 0.6 [h = 1] O',  O' = clip((O - O_naive) / (1 - O_naive), 0, 1),  and the task the
# mean over its items. p is the item's satisfied-constraint fraction, h its hard-constraint fraction, O its objective
# (lower bound / cost: 1 = the bound, which is the only ceiling), O_naive the O of the task's naive design.
# O_naive: no naive design usable for this task: O_naive = 0.
FINAL_W_P, FINAL_W_GO = 0.4, 0.6
O_NAIVE = 0.0


def _final_item(p: float, h: float, O: float, o_naive: float = O_NAIVE) -> float:
    gate = 1.0 if h >= 1.0 - 1e-9 else 0.0
    o = min(1.0, max(0.0, ((O or 0.0) - o_naive) / (1.0 - o_naive)))
    return FINAL_W_P * p + FINAL_W_GO * gate * o

class NotRecomputable(Exception):
    pass


def grader_dir() -> Path:
    env = os.environ.get("EQ1_GRADER_DIR")
    cands = [Path(env)] if env else []
    for c in cands:
        if (c / "grading").is_dir():
            return c
    raise NotRecomputable(f"grader dir not found (tried {', '.join(map(str, cands)) or 'no EQ1_GRADER_DIR'})")


def _read_json(p: Path):
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def _stored_reward(v: Path):
    d = _read_json(v / "reward.json")
    if isinstance(d, dict) and d.get("reward") is not None:
        return float(d["reward"])
    try:
        return float((v / "reward.txt").read_text().strip())
    except (OSError, ValueError):
        return None


def load(trial_dir, extracted: dict | None = None) -> dict:
    v = Path(trial_dir) / "verifier"
    return {"grade": _read_json(v / "grade.json"), "stored": _stored_reward(v), "extracted": extracted}


def _ungraded(stored, why: str, n: int = 0) -> dict:
    if stored not in (None, 0, 0.0):
        raise NotRecomputable(f"{why}, but a positive stored reward {stored!r} cannot be rebuilt")
    return {"stored": 0.0, "current": 0.0, "eq1": 0.0, "items": n, "note": f"ungraded ({why})"}


def _clip(x: float) -> float:
    return min(1.0, max(0.0, x))


def _exact_O(it: dict) -> float:
    O = float(it.get("O", 0.0) or 0.0)
    raw, bnd = it.get("objective_raw"), BOUND.get(it.get("item_id"))
    if raw is None or bnd is None:
        return O
    raw = float(raw)
    if raw > 1e-9:
        cand = max(0.0, min(1.0, bnd / raw))
    else:
        cand = 1.0 if bnd <= 1e-9 else 0.0
    return cand if abs(round(cand, 4) - O) < 1e-9 else O


def rescore(bundle: dict) -> dict:
    if "grade" not in bundle or "stored" not in bundle:
        bundle = {"grade": bundle, "stored": None, "extracted": None}
    grade, stored = bundle["grade"], bundle["stored"]
    if not isinstance(grade, dict):
        return _ungraded(stored, "no verifier grade.json")
    if stored is None:
        stored = float(grade.get("score", grade.get("combined_score", 0.0)) or 0.0)
    m = grade.get("metrics") or {}
    fe = m.get("field_eng") if isinstance(m, dict) else None
    status = grade.get("exec_status", m.get("exec_status"))
    try:
        valid = float(grade.get("valid", m.get("valid", 0.0)) or 0.0)
    except (TypeError, ValueError):
        valid = 0.0
    items = (fe or {}).get("items") if isinstance(fe, dict) else None
    if status != "ok" or valid <= 0.0 or not items:
        return _ungraded(stored, f"exec_status={status}, valid={valid}", len(items or []))
    if "hard_families" in fe and (set(fe["hard_families"]) != set(HARD) or
                                  set(fe.get("soft_families", [])) != set(FAMILIES) - set(HARD)):
        raise NotRecomputable("family registry differs from this grader version")

    cur_rows, eq_rows, hs = [], [], []
    n_forf = n_present = 0
    for it in items:
        failed = set(it.get("failed_families") or [])
        P = int(it.get("P", 0))
        O = _exact_O(it)
        forf = list(it.get("forfeited_by") or [])
        if P:
            n_pass = sum(1 for f in FAMILIES if f not in failed)
            n_hard = sum(1 for f in HARD if f not in failed)
            p_old = n_pass / len(FAMILIES)
            G = int(n_hard == len(HARD) and not forf)
            A = int(n_pass == len(FAMILIES) and not forf)
        else:
            n_pass = n_hard = 0
            p_old, G, A = 0.0, 0, 0
        if int(it.get("G", G)) != G or int(it.get("A", A)) != A or abs(float(it.get("p", p_old)) - round(p_old, 4)) > 1e-9:
            raise NotRecomputable(f"{it.get('item_id')}: stored p/G/A disagree with failed_families")
        cur_rows.append(round(W_P2 * p_old * p_old + W_G * G * O + W_A * A * O, 4))
        if P:
            n_present += 1
            reg = 0 if forf else 1
            n_forf += 1 - reg
            p = (n_pass + reg) / (len(FAMILIES) + 1)
            h = (n_hard + reg) / (len(HARD) + 1)
            eq_rows.append(round(_final_item(p, h, O), 4))
            hs.append(h)
        else:
            eq_rows.append(0.0)
    current = _clip(round(mean(cur_rows), 4))
    eq1 = _clip(round(mean(eq_rows), 4))
    note = (f"{len(items)} items, {n_present} present; register_hard fails on {n_forf} (B8 forfeit); "
            f"mean h={(sum(hs) / len(hs)) if hs else 0.0:.3f}")
    if len(items) != N_ITEMS:
        note += f"; expected {N_ITEMS} items"
    return {"stored": float(stored), "current": current, "eq1": eq1, "items": len(items), "note": note}


# ------------------------------------------------ in the verifier: the grader's output -> the paper's score
# The re-score above reads a trial folder (verifier/ with the grader's outputs, verifier/submission/submission.zip);
# this builds one from the verifier's own files and applies the result. tests/test.sh runs it twice, once per role:
#
#   paper_score.py score --verifier /logs/verifier --submission <the collected submission.zip> --grader-dir <dir>
#       as the grader's user where the grader runs as one: re-scores and prints one JSON object; exits non-zero,
#       printing nothing, when the grade cannot be re-scored (the trial is then not measured, never scored by the
#       grader's own rule)
#   paper_score.py apply --result <that JSON> --grade /logs/verifier/grade.json
#       as root: grade.json's reward becomes the paper's score, its own reward kept as grader_reward
#   paper_score.py apply-native --result <that JSON> --verifier /logs/verifier
#       as root, for a grader that writes reward.txt: it becomes the paper's score, the grader's own kept as
#       reward.delivered.txt, the record written to paper_score.json (metrics.json stays as the grader wrote it)
import argparse
import json
import math
import os
import sys
import tempfile
from pathlib import Path

PAPER_SCORING = "final scoring rule: 0.4 p + 0.6 [h=1] O'"
# rescore() also rebuilds the grader's own rule from the stored components ("current"): a rebuild that differs from
# the grader's reward means the grade was not read the way the re-score expects, so no reward is written
CHECK_TOL = 1e-5


class PaperScoreError(Exception):
    """The grade could not be re-scored: no reward is written."""


def _number(x) -> float | None:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def _grader_folder(grader_dir: Path, into: Path) -> Path:
    """The folder EQ1_GRADER_DIR names: for a verifier image that installs the grading folder itself (its
    verification/ at the top, no grading/ inside), a folder whose grading/ links to it; else grader_dir itself (the
    folder holding the grader, as the re-score looks for it)."""
    if not grader_dir.is_dir():
        raise PaperScoreError(f"no grader folder at {grader_dir}")
    if (grader_dir / "verification").is_dir() and not (grader_dir / "grading").exists():
        root = into / "grader"
        root.mkdir()
        (root / "grading").symlink_to(grader_dir.resolve(), target_is_directory=True)
        return root
    return grader_dir


def build_trial(verifier: Path, submission: Path | None, into: Path) -> Path:
    """A trial folder in `into`: verifier/ links each regular file at the top of `verifier`, adds reward.json from
    grade.json's reward when the grader wrote no reward file, and links submission/submission.zip to `submission`
    when that is a regular file."""
    trial = into / "trial"
    v = trial / "verifier"
    v.mkdir(parents=True)
    for p in sorted(verifier.iterdir()):
        if p.name != "submission" and p.is_file() and not p.is_symlink():
            (v / p.name).symlink_to(p.resolve())
    if not (v / "reward.json").exists() and not (v / "reward.txt").exists() and (v / "grade.json").is_file():
        try:
            reward = json.loads((v / "grade.json").read_text(encoding="utf-8")).get("reward")
        except (OSError, ValueError, AttributeError):
            reward = None
        if _number(reward) is None:
            raise PaperScoreError("grade.json holds no numeric reward")
        (v / "reward.json").write_text(json.dumps({"reward": reward}), encoding="utf-8")
    if submission is not None and submission.is_file() and not submission.is_symlink():
        (v / "submission").mkdir()
        (v / "submission" / "submission.zip").symlink_to(submission.resolve())
    return trial


def paper_score(verifier: Path, submission: Path | None, grader_dir: Path) -> dict:
    """The paper's score of the grade in `verifier` (the record apply writes); PaperScoreError when there is none."""
    with tempfile.TemporaryDirectory(prefix="paper_score_") as tmp:
        tmp = Path(tmp)
        os.environ["EQ1_GRADER_DIR"] = str(_grader_folder(grader_dir, tmp))
        trial = build_trial(verifier, submission, tmp)
        try:
            extracted = extract(trial) if NEEDS_SUBMISSION else None
            r = rescore(load(trial, extracted))
        except NotRecomputable as e:
            raise PaperScoreError(f"not recomputable: {e}") from None
    eq1, stored, current = _number(r.get("eq1")), _number(r.get("stored")), _number(r.get("current"))
    if eq1 is None or not 0.0 <= eq1 <= 1.0:
        raise PaperScoreError(f"the re-score gives {r.get('eq1')!r}, not a number from 0 to 1")
    if stored is None or current is None:
        raise PaperScoreError(f"the re-score read no grader reward ({r.get('stored')!r}) or rebuilt none "
                              f"({r.get('current')!r})")
    if abs(current - stored) > CHECK_TOL:
        raise PaperScoreError(f"the re-score rebuilds the grader's rule as {current!r}, the grader gave {stored!r}")
    return {"scoring": PAPER_SCORING, "reward": eq1, "grader_reward": stored, "grader_rule_rebuilt": current,
            "items": r.get("items"), "note": r.get("note")}


def read_result(path: Path) -> dict:
    """The record `score` printed, checked again by the process that writes the reward."""
    try:
        res = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperScoreError(f"no paper score record: {e}") from None
    if not isinstance(res, dict) or res.get("scoring") != PAPER_SCORING:
        raise PaperScoreError("the paper score record is not one")
    reward, grader = _number(res.get("reward")), _number(res.get("grader_reward"))
    if reward is None or not 0.0 <= reward <= 1.0 or grader is None:
        raise PaperScoreError(f"the paper score record holds reward {res.get('reward')!r}, grader reward "
                              f"{res.get('grader_reward')!r}")
    return res


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.paper")
    tmp.write_text(text, encoding="utf-8")
    tmp.chmod(0o644)
    os.replace(tmp, path)


def apply_grade(result: Path, grade: Path) -> float:
    """grade.json with the paper's score as its reward and the grader's own as grader_reward."""
    res = read_result(result)
    g = json.loads(grade.read_text(encoding="utf-8"))
    if not isinstance(g, dict) or "grader_reward" in g:
        raise PaperScoreError("grade.json is not a grader's grade, or was re-scored already")
    own = _number(g.get("reward"))
    if own is None or abs(own - res["grader_reward"]) > CHECK_TOL:
        raise PaperScoreError(f"grade.json's reward {g.get('reward')!r} is not the one re-scored "
                              f"({res['grader_reward']!r})")
    out = {**g, "reward": res["reward"], "grader_reward": g["reward"], "scoring": PAPER_SCORING,
           "paper_score": {k: res.get(k) for k in ("grader_rule_rebuilt", "items", "note")}}
    _write(grade, json.dumps(out, indent=2, ensure_ascii=False, default=str) + "\n")
    return res["reward"]


def apply_native(result: Path, verifier: Path) -> float:
    """reward.txt as the paper's score; the grader's reward kept as reward.delivered.txt, the record as
    paper_score.json."""
    res = read_result(result)
    delivered = (verifier / "reward.txt").read_text(encoding="utf-8")
    own = _number(float(delivered.strip()))
    if own is None or abs(own - res["grader_reward"]) > CHECK_TOL:
        raise PaperScoreError(f"reward.txt holds {delivered.strip()!r}, not the reward re-scored "
                              f"({res['grader_reward']!r})")
    _write(verifier / "reward.delivered.txt", delivered)
    _write(verifier / "paper_score.json", json.dumps(res, indent=2, ensure_ascii=False, default=str) + "\n")
    (verifier / "reward.json").unlink(missing_ok=True)
    _write(verifier / "reward.txt", f"{res['reward']:.17g}\n")
    return res["reward"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="the paper's score of this task's grade")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("--verifier", type=Path, required=True)
    s.add_argument("--submission", type=Path)
    s.add_argument("--grader-dir", type=Path, required=True)
    a_ = sub.add_parser("apply")
    a_.add_argument("--result", type=Path, required=True)
    a_.add_argument("--grade", type=Path, required=True)
    n = sub.add_parser("apply-native")
    n.add_argument("--result", type=Path, required=True)
    n.add_argument("--verifier", type=Path, required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "score":
            # the grader's code the re-score runs may print, itself or in a child process: everything but the record
            # goes to stderr
            out = os.fdopen(os.dup(1), "w")
            sys.stdout.flush()
            os.dup2(2, 1)
            out.write(json.dumps(paper_score(a.verifier, a.submission, a.grader_dir)) + "\n")
            out.close()
        elif a.cmd == "apply":
            print(f"paper score {apply_grade(a.result, a.grade)!r} -> {a.grade}", file=sys.stderr)
        else:
            print(f"paper score {apply_native(a.result, a.verifier)!r} -> {a.verifier / 'reward.txt'}",
                  file=sys.stderr)
    except PaperScoreError as e:
        print(f"PAPER SCORE FAILED: {e}", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 -- any failure leaves the trial unmeasured, never scored another way
        print(f"PAPER SCORE FAILED: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
