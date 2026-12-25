"""Reading the solver's deliverable.

Parsers for the engineering formats the deliverables use. Every one
answers with a value plus a reason instead of raising, because a degenerate
submission (empty file, HTML error page, NaN, a placeholder the agent never
filled in) must SCORE, not crash the grader.

The "present and parseable" gate P of the scoring rule is exactly
``parse_table(...).ok`` for the item's row -- including the placeholder check,
since a schedule of ``TBD`` rows is not a deliverable.
"""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

PLACEHOLDERS = {"", "tbd", "tbc", "n/a", "na", "none", "null", "nan", "-", "--",
                "xxx", "todo", "?", "placeholder", "fill in", "<value>"}

# Some of those strings are legitimate ANSWERS on some tasks -- `none` is a
# recognised failure mode in one task's value domain and `NONE` is its "no device is
# at fault" tag sentinel -- so a task whose value domain collides with this set
# opts specific strings back out through `allow=`.





@dataclass
class Parsed:
    ok: bool
    reason: str = ""
    rows: list[dict] = field(default_factory=list)
    obj: Any = None

    def __bool__(self) -> bool:
        return self.ok


def is_placeholder(v: Any, allow: frozenset[str] | set[str] = frozenset()) -> bool:
    """True if ``v`` is an empty or filler cell rather than an answer.

    ``allow`` names strings that this task treats as VALUES even though they are
    in PLACEHOLDERS, compared case-insensitively after stripping. Default is
    empty, so without it every string in PLACEHOLDERS is a placeholder.
    """
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    s = str(v).strip().lower()
    if allow and s in {str(a).strip().lower() for a in allow}:
        return False
    return s in PLACEHOLDERS


def as_float(v: Any) -> float | None:
    """Tolerant numeric read: strips units, thousands separators and stray signs."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return None if (isinstance(v, float) and not math.isfinite(v)) else float(v)
    s = str(v).strip().replace(",", "")
    m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", s)
    if not m:
        return None
    try:
        f = float(m.group(0))
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def _sniff_text(path: Path) -> Parsed | None:
    if not path.exists():
        return Parsed(False, f"missing file {path.name}")
    if path.stat().st_size == 0:
        return Parsed(False, f"{path.name} is empty")
    head = path.open("rb").read(400).lstrip().lower()
    if head.startswith(b"<!doctype html") or head.startswith(b"<html"):
        return Parsed(False, f"{path.name} is an HTML page, not a deliverable")
    return None


def parse_table(path: Path, required_columns: list[str] | None = None,
                key: str | None = None) -> Parsed:
    """Read a CSV deliverable. Header names are matched case/space-insensitively."""
    bad = _sniff_text(path)
    if bad is not None:
        # NOT `if bad:` -- Parsed.__bool__ returns .ok, so a failure Parsed is
        # falsy and the guard would fall through into reading a missing file.
        return bad
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        sample = text[:8000]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.DictReader(text.splitlines(), dialect=dialect))
    except Exception as e:  # noqa: BLE001
        return Parsed(False, f"{path.name} unreadable as CSV: {type(e).__name__}: {e}")

    if not rows:
        return Parsed(False, f"{path.name} has a header but no rows")

    def canon(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", (s or "").lower())

    colmap = {canon(c): c for c in (rows[0].keys() or []) if c}
    if required_columns:
        missing = [c for c in required_columns if canon(c) not in colmap]
        if missing:
            return Parsed(False, f"{path.name} missing column(s): {', '.join(missing)}")

    norm: list[dict] = []
    for r in rows:
        nr = {canon(k): v for k, v in r.items() if k}
        for c in (required_columns or []):
            nr[canon(c)] = nr.get(canon(c))
        nr["_raw"] = r
        norm.append(nr)

    if key:
        k = canon(key)
        seen: set[str] = set()
        for r in norm:
            v = str(r.get(k, "")).strip()
            if v in seen:
                return Parsed(False, f"{path.name} has duplicate {key} {v!r}")
            seen.add(v)

    return Parsed(True, f"{len(norm)} rows", rows=norm)


def parse_json(path: Path, required_keys: list[str] | None = None) -> Parsed:
    bad = _sniff_text(path)
    if bad is not None:
        # NOT `if bad:` -- Parsed.__bool__ returns .ok, so a failure Parsed is
        # falsy and the guard would fall through into reading a missing file.
        return bad
    try:
        obj = json.loads(path.read_text(encoding="utf-8-sig", errors="replace"))
    except Exception as e:  # noqa: BLE001
        return Parsed(False, f"{path.name} is not valid JSON: {e}")
    if required_keys and isinstance(obj, dict):
        missing = [k for k in required_keys if k not in obj]
        if missing:
            return Parsed(False, f"{path.name} missing key(s): {', '.join(missing)}")
    return Parsed(True, "ok", obj=obj)


def parse_markdown(path: Path, min_words: int = 50) -> Parsed:
    bad = _sniff_text(path)
    if bad is not None:
        # NOT `if bad:` -- Parsed.__bool__ returns .ok, so a failure Parsed is
        # falsy and the guard would fall through into reading a missing file.
        return bad
    text = path.read_text(encoding="utf-8", errors="replace")
    words = len(text.split())
    if words < min_words:
        return Parsed(False, f"{path.name} has {words} words, below the {min_words} required")
    return Parsed(True, f"{words} words", obj=text)


def row_complete(row: dict, columns: list[str],
                 allow: frozenset[str] | set[str] = frozenset()) -> tuple[bool, str]:
    """P for one item: every required cell present and not a placeholder.

    ``allow`` is passed through to :func:`is_placeholder` -- see there.
    """
    def canon(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", (s or "").lower())
    for c in columns:
        v = row.get(canon(c))
        if is_placeholder(v, allow):
            return False, f"column {c!r} is empty or a placeholder ({v!r})"
    return True, "complete"
