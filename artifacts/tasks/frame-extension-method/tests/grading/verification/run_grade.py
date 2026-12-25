#!/usr/bin/env python3
"""field_eng — grading entrypoint (a shim over `grade.py`).

Usage: {python} verification/run_grade.py <submission.zip> --metrics-out metrics.json
                                          [--artifacts-out artifacts.json]
Env:   FIELD_ENG_SPLIT = heldout (default) | dev

The task's own grader (`grade.py`, via `gradelib.runner`) takes a submission
DIRECTORY and writes `{"score", "status", ...}`. The verifier
delivers a single candidate FILE and reads `{"combined_score", "valid"}` out of
`metrics.json`. This shim is the whole of the difference:

  1. unzip the candidate into a scratch directory the grader can read but the
     candidate could not write (`gradelib.runner` re-checks containment);
  2. flatten it, so a package zipped as `output/…` or `submission/…` grades the
     same as one zipped flat — the grader looks its deliverables up by bare name;
  3. run `grade.py` as a SUBPROCESS, so that even a grader that dies leaves this
     process alive to write a numeric score. `grade.py` already contains
     its own catch-all; this is the second belt, not the first.
  4. translate the metrics keys, keeping the grader's own payload verbatim
     under `field_eng` so nothing is lost in the round trip.

`valid` is 1 exactly when the grader ran to completion (`status == "ok"`), which
includes a well-formed submission that scored 0.0. It is 0 for ERR_NO_SUBMISSION,
ERR_TIMEOUT and ERR_EXEC — a missing or unreadable deliverable, not a bad one.

Nothing here scores. Every number in `metrics.json` is computed by `grade.py`.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GRADING = HERE.parent

ZIP_MAX_BYTES = 40 * 1024 * 1024
ZIP_MAX_FILES = 400
ZIP_MAX_UNCOMPRESSED = 4 * ZIP_MAX_BYTES
GRADE_TIMEOUT_S = 2400


def unpack(candidate: Path, dest: Path) -> str:
    """Extract `candidate` into `dest` and flatten it. Returns "" or a reason."""
    if not candidate.exists():
        return "no candidate file"
    if candidate.stat().st_size > ZIP_MAX_BYTES:
        return "zip too large"
    raw = dest / "raw"
    raw.mkdir(parents=True)
    try:
        with zipfile.ZipFile(candidate) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            if len(infos) > ZIP_MAX_FILES:
                return "zip too many files"
            if sum(i.file_size for i in infos) > ZIP_MAX_UNCOMPRESSED:
                return "zip too large uncompressed"
            for i in infos:
                name = i.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/"):
                    continue  # zip-slip
                target = raw / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(i) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
    except Exception as e:  # noqa: BLE001
        return f"not a valid zip: {type(e).__name__}"

    # Flatten. The grader resolves each deliverable as `submission/<bare name>`,
    # so a package zipped with its `output/` prefix intact — which is what the
    # instruction's own wording invites — must not be read as an empty package.
    # Shallowest path wins, so a top-level file always beats a nested namesake
    # and a solver cannot shadow its own deliverable with a copy in a subfolder.
    flat = dest / "sub"
    flat.mkdir()
    for p in sorted(raw.rglob("*"), key=lambda q: (len(q.parts), str(q))):
        if p.is_file() and not (flat / p.name).exists():
            shutil.copy2(p, flat / p.name)
    return ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("candidate")
    ap.add_argument("--metrics-out", default="metrics.json")
    ap.add_argument("--artifacts-out", default=None)
    a = ap.parse_args()

    split = os.environ.get("FIELD_ENG_SPLIT", "heldout")
    if split not in ("heldout", "dev"):
        split = "heldout"

    metrics = {"combined_score": 0.0, "valid": 0.0, "split": split,
               "exec_status": "ERR_GRADE", "task": GRADING.name}
    artifacts: dict = {}
    work = Path(tempfile.mkdtemp(prefix="field_eng_grade_"))
    try:
        note = unpack(Path(a.candidate), work)
        if note:
            metrics["exec_status"] = "ERR_NO_SUBMISSION"
            metrics["note"] = note
        else:
            out = work / "metrics_inner.json"
            proc = subprocess.run(
                [sys.executable, str(GRADING / "grade.py"),
                 "--submission", str(work / "sub"),
                 "--truth", str(GRADING / "data"),
                 "--world", str(GRADING),          # required by the CLI, unread
                 "--split", split,
                 "--out", str(out)],
                cwd=str(GRADING), capture_output=True, timeout=GRADE_TIMEOUT_S,
                check=False,
            )
            artifacts["returncode"] = proc.returncode
            artifacts["stderr_tail"] = proc.stderr[-2000:].decode("utf-8", "replace")
            if out.exists():
                inner = json.loads(out.read_text(encoding="utf-8"))
                status = inner.get("status", "ERR_EXEC")
                metrics["combined_score"] = float(inner.get("score", 0.0) or 0.0)
                metrics["valid"] = 1.0 if status == "ok" else 0.0
                metrics["exec_status"] = status
                metrics["split"] = inner.get("split", split)
                metrics["field_eng"] = inner
                for k in ("n_items", "mean_p", "mean_O", "frac_gated",
                          "frac_full_compliance"):
                    if k in inner:
                        metrics[k] = inner[k]
                artifacts["per_family_pass_rate"] = inner.get("per_family_pass_rate")
                artifacts["per_item"] = inner.get("per_item")
            else:
                metrics["exec_status"] = "ERR_EXEC"
                metrics["note"] = "grade.py produced no metrics"
    except subprocess.TimeoutExpired:
        metrics["exec_status"] = "ERR_TIMEOUT"
    except Exception as e:  # noqa: BLE001
        metrics["exec_status"] = "ERR_GRADE"
        metrics["note"] = f"{type(e).__name__}: {e}"
    finally:
        shutil.rmtree(work, ignore_errors=True)

    Path(a.metrics_out).write_text(json.dumps(metrics, indent=1), encoding="utf-8")
    if a.artifacts_out:
        Path(a.artifacts_out).write_text(json.dumps(artifacts, indent=1, default=str),
                                         encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
