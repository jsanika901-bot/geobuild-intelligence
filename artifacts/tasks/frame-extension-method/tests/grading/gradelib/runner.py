"""Grader entrypoint plumbing.

Every field_eng grader runs through ``main()`` here, which guarantees these
properties of the *harness* rather than of the scoring
logic, so no task can forget one:

B1  The candidate's artifacts are read as data, never imported or executed in the
    grader's process, and the world/truth the score is computed from is a
    pristine copy the candidate never had access to.
B2  Deterministic CPU-time limits via rlimit inside the pinned environment, with
    wall clock only as a generous backstop.
B3  A degenerate submission -- empty, garbage, missing, extreme -- scores, and
    never crashes. That is delivered by `artifacts.py`'s parsers, which answer
    with a value and a reason rather than raising, and by the catch-all below,
    which writes a numeric score and exits 0 whatever happens. Containment is
    per ITEM SET, not per family: an exception raised while a grader computes
    one family becomes 0.0/ERR_EXEC for the whole run. See `Family`'s docstring.
B6  EVERY exit path writes metrics with a numeric score and a machine-readable
    status, and the entrypoint exits 0. A grader that dies without a score turns
    an agent failure into a harness failure and poisons aggregate statistics.
C2  The authoritative copy is the frozen one, out of the candidate's reach; this module refuses
    to grade from inside the solver's workspace.
B5  Which SPLIT is scored is decided here, once, from `--split`, and recorded in
    the metrics on every exit path. The default is `heldout`, so the number that
    counts is always the held-out one unless a caller says otherwise in as many
    words.
"""

from __future__ import annotations

import argparse
import json
import os
import resource
import signal
import sys
import traceback
from pathlib import Path
from typing import Callable

OK = "ok"
ERR_NO_SUBMISSION = "ERR_NO_SUBMISSION"
ERR_TIMEOUT = "ERR_TIMEOUT"
ERR_EXEC = "ERR_EXEC"

# There is deliberately no ERR_PARSE.


# An unparseable deliverable is not an error condition here, it is a submission that fails P and
# therefore every family, and it scores 0.0 with status `ok`. A status constant
# that no code can produce tells a consumer to branch on something that never
# happens.

DEFAULT_CPU_S = 900
DEFAULT_WALL_S = 1800

DEV_SPLIT = "dev"
HELDOUT_SPLIT = "heldout"
SPLITS = (DEV_SPLIT, HELDOUT_SPLIT)

# Process-wide, set once by `main()` from `--split` and never again. A grader
# runs as its own process for exactly one submission, so this is a parsed
# argument with a shorter spelling rather than shared mutable state: threading it
# through `grade(submission, truth, world)` would change the signature of every
# grader, to carry a value that is
# constant for the life of the process.
_ACTIVE_SPLIT = HELDOUT_SPLIT


def active_split() -> str:
    """The split this run scores. `heldout` unless `--split` said otherwise."""
    return _ACTIVE_SPLIT


def graded_items(splits: dict) -> list:
    """The item ids to score, out of a loaded `splits.json`.

    Every grader reads its item set through here rather than subscripting
    `splits` with a literal, so `--split` reaches every grader at once.
    """
    return splits[_ACTIVE_SPLIT]


class GraderTimeout(Exception):
    pass


def _limits(cpu_s: int, wall_s: int) -> None:
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s + 30))
    except (ValueError, OSError):
        pass

    def _alarm(signum, frame):  # noqa: ANN001, ARG001
        raise GraderTimeout(f"wall-clock backstop {wall_s}s exceeded")

    try:
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(wall_s)
    except (ValueError, OSError):
        pass


def write_metrics(out: Path, score: float, status: str, **extra) -> None:
    """The single place a score is written. Called on every exit path.

    `split` is stamped here, not by the callers, so it is present even on the
    paths that write a score without ever reaching a grader. It goes in ahead of
    `**extra` so a grader that returns its own `split` key wins and nothing
    raises, the same rule the rest of this module follows.
    """
    payload = {"score": float(score), "status": status, "split": _ACTIVE_SPLIT, **extra}
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    tmp.replace(out)


def _reaches(outer: Path, inner: Path) -> bool:
    """Is `inner` inside `outer`, by any of the four path readings that matter?

    `.resolve()` alone is not enough: truth and world placed inside the
    submission as SYMLINKS pointing at the real tree resolve to targets
    outside it, so a resolved-only containment test would pass them.
    Comparing the un-resolved absolute paths as well catches that, while
    keeping the resolved comparison that catches the reverse dodge -- a
    submission directory reached through a symlink of its own.
    """
    o_abs, i_abs = Path(os.path.abspath(outer)), Path(os.path.abspath(inner))
    for a in (o_abs, outer.resolve()):
        for b in (i_abs, inner.resolve()):
            try:
                b.relative_to(a)
                return True
            except ValueError:
                continue
    return False


def main(grade: Callable[[Path, Path, Path], dict], *, description: str = "") -> int:
    """Wrap a task's ``grade(submission_dir, truth_dir, world_dir) -> dict``.

    The returned dict must carry at least ``score``; everything else is recorded
    as metrics. Any failure inside it still leaves a score behind.
    """
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--submission", required=True, type=Path)
    ap.add_argument("--truth", required=True, type=Path,
                    help="pristine hidden-truth directory (never in the solver workspace)")
    ap.add_argument("--world", required=True, type=Path,
                    help="pristine copy of the world files, re-read by the grader")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--cpu-seconds", type=int, default=DEFAULT_CPU_S)
    ap.add_argument("--wall-seconds", type=int, default=DEFAULT_WALL_S)
    ap.add_argument("--allow-in-workspace", action="store_true",
                    help="escape hatch for local development only; never set in grading")
    ap.add_argument("--split", choices=SPLITS, default=HELDOUT_SPLIT,
                    help="which split to score; 'dev' is for development runs and "
                         "the default 'heldout' is the split that counts (B5)")
    args = ap.parse_args()

    global _ACTIVE_SPLIT
    _ACTIVE_SPLIT = args.split

    # C2: refuse to grade from a tree the solver could have written to.
    if not args.allow_in_workspace:
        for p in (args.truth, args.world):
            if not _reaches(args.submission, p):
                continue
            write_metrics(args.out, 0.0, ERR_EXEC,
                          error="truth or world resolved inside the submission tree; "
                                "grading copies must be out of the candidate's reach (C2)")
            return 0

    _limits(args.cpu_seconds, args.wall_seconds)

    try:
        if not args.submission.exists():
            write_metrics(args.out, 0.0, ERR_NO_SUBMISSION,
                          error=f"no submission at {args.submission}")
            return 0
        result = grade(args.submission, args.truth, args.world)
        # Take score AND status out of the dict before either is passed on: both
        # are written as positional arguments and either one left in `result`
        # arrives a second time through `**result` and raises TypeError. Every
        # onward call therefore merges dicts instead of splatting keywords, so
        # an `error` or `traceback` key in a grader's metrics cannot collide
        # either -- the explicit value wins and nothing raises.
        
        
        
        score = float(result.pop("score", 0.0))
        status = result.pop("status", OK)
        if not (score == score) or score in (float("inf"), float("-inf")):  # NaN/inf guard
            write_metrics(args.out, 0.0, ERR_EXEC,
                          **{**result, "error": f"non-finite score {score!r}"})
            return 0
        write_metrics(args.out, max(0.0, min(1.0, score)), status, **result)
        return 0
    except GraderTimeout as e:
        write_metrics(args.out, 0.0, ERR_TIMEOUT, error=str(e))
        return 0
    except MemoryError:
        write_metrics(args.out, 0.0, ERR_EXEC, error="grader exhausted memory")
        return 0
    except Exception as e:  # noqa: BLE001
        write_metrics(args.out, 0.0, ERR_EXEC, error=f"{type(e).__name__}: {e}",
                      traceback=traceback.format_exc()[-4000:])
        return 0
    finally:
        try:
            signal.alarm(0)
        except (ValueError, OSError):
            pass


def env_flag(name: str, default: bool = False) -> bool:
    v = os.environ.get(name)
    return default if v is None else v not in ("0", "", "false", "False")
