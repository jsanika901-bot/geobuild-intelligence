"""Constraint-register scoring.

The solver delivers a register of the requirements it applied: document, clause
or table, value, and the items it binds. Scoring it is what makes corpus
navigation a *measured* property instead of an input property -- a solver that
happens to satisfy a limit without having found the governing clause does not get
credit for having engineered to it.

Two rules are implemented here:

B8  Matching is robust to naming. Document titles and clause formats are matched
    through an explicit alias map that ships with the grader; nothing is guessed.
    A HARD requirement absent from the register forfeits the objective credit of
    the items it binds.

B11 Precision penalises WRONG rows, not EXTRA rows. A solver that applies and
    cites more genuine requirements than the map happens to index must not be
    punished for thoroughness, so precision counts only rows that should not have
    been filed -- distractors, superseded documents, fabricated clauses -- and
    extra correct rows are neutral. Any floor or row cap is disclosed in the
    instruction; an undisclosed threshold is a cliff the solver cannot aim for.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

VALUE_FROM = "value_from"


def norm_key(v: Any) -> str:
    """Fold case, punctuation and whitespace so 'UFC 3-520-01' == 'ufc3_520_01'.

    Takes any cell value, not just a string: values read out of a CSV may be
    ``None`` or a number.
    """
    return re.sub(r"[^a-z0-9]", "", str(v or "").strip().lower())


_norm = norm_key


_json_cache: dict[tuple, Any] = {}


def _load_json(path: Path) -> Any:
    """Read and cache one derived-data file, keyed so an edit invalidates it."""
    try:
        st = path.stat()
    except OSError:
        return None
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _json_cache:
        try:
            _json_cache[key] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            _json_cache[key] = None
    return _json_cache[key]


def resolve_value_from(spec: str, data_dir: Path) -> tuple[float | None, str]:
    """Resolve one ``value_from`` reference against the derived grading data.

    ``spec`` is ``"<file>.json:<dotted.key>"`` -- the file under
    ``grading/data/`` that holds the derived number, and the key path
    inside it. Returns ``(value, "")`` or ``(None, why)``.
    """
    if not isinstance(spec, str) or ":" not in spec:
        return None, (f"value_from {spec!r} is not '<file>.json:<dotted.key>'; "
                      f"the file must be named, not implied")
    fname, _, keypath = spec.partition(":")
    fname, keypath = fname.strip(), keypath.strip()
    if not fname or not keypath:
        return None, f"value_from {spec!r} names an empty file or key"
    obj = _load_json(Path(data_dir) / fname)
    if obj is None:
        return None, f"value_from names {fname}, which does not exist or does not parse"
    node = obj
    for part in keypath.split("."):
        node = node.get(part) if isinstance(node, dict) else None
    if isinstance(node, bool) or not isinstance(node, (int, float)):
        return None, f"value_from key {keypath!r} is not a number in {fname}"
    return float(node), ""


def entry_value(entry: dict, data_dir: Path) -> float | None:
    """The expected numeric value of one register entry, for :class:`MapEntry`.

    An entry either declares ``value_from`` -- in which case the number is READ
    from the derived data and this map holds no copy of it -- or carries a
    literal ``value``, which must be a transcription from a shipped source
    document rather than a copy of a derived number.
    This function is what makes the declared form authoritative at grade time.
    """
    src = entry.get(VALUE_FROM)
    if src:
        val, why = resolve_value_from(src, data_dir)
        if why:
            raise ValueError(f"{entry.get('req_id', '?')}: {why}")
        return val
    v = entry.get("value")
    if v is None or isinstance(v, bool):
        return None
    return float(v)


_CLAUSE_LEAD = re.compile(
    r"^(?:table|tbl|section|sect|sec|clause|cl|paragraph|para|article|art|[ts])"
    r"(?![a-z])\.?\s*")


def _norm_clause(s: str) -> str:
    """Normalise a clause/table id: 'Table 9-3' == 'table 9.3' == 'T9-3'.

    One leading noise word is dropped, then every run of non-alphanumerics
    becomes a dot. Two properties of that leading pattern are load-bearing:

    * Longest first. If ``para`` preceded ``paragraph`` (or ``art`` preceded
      ``article``), the longer word could never match: "paragraph
      (c)(1)" -- which is the idiom 29 CFR uses to cross-reference ITSELF
      ("paragraph (c)(1) of this section") -- would normalise to ``graph.c.1``.

    * The word must END where the pattern says it does. ``s`` and ``t`` are on
      the list so that "S 5.5" and "T9-3" work, but without the lookahead they
      would also bite the first letter off every clause id beginning with one:
      "Sheet 3" would become ``heet.3``, "Step 5" ``tep.5``, "test T01"
      ``est.t01``. ``(?![a-z])`` keeps the single letters working in front of a
      digit or a separator, which is the only place they are meant to fire.
    """
    s = (s or "").lower().strip()
    s = _CLAUSE_LEAD.sub("", s)
    s = re.sub(r"[^a-z0-9]+", ".", s).strip(".")
    return s


def _doc_specificity(d: str, aliases: list[str]) -> tuple[int, int] | None:
    """How confidently document string ``d`` (already normalised) identifies
    one of ``aliases``, or ``None`` if none of them relate to it at all.

    An honest citation is routinely LONGER than the curated alias ("CTP-04
    rev C" against an alias of just "CTP-04"), so containment has to work in
    both directions -- but the same bidirectional containment means a doc
    string can legitimately overlap BOTH a real entry's alias and a
    distractor's alias (a superseded "CTP-04 rev B" contains the entry's
    "CTP-04" alias; the entry's "CTP-04 rev C" citation contains nothing of
    the distractor's "CTP-04 rev B" alias, but does contain "CTP-04").
    Neither "first list checked wins" nor "one containment direction only"
    resolves that ambiguity correctly -- specificity does: an exact
    normalised match is more specific
    than any containment, and among containments the longer overlap is more
    specific. Callers compare these tuples across ALL candidates (entries
    and distractors together) and let the most specific one win (B8/B11).
    """
    best: tuple[int, int] | None = None
    if not d:
        return None
    for a in aliases:
        an = _norm(a)
        if not an:
            continue
        if d == an:
            score = (2, len(an))
        elif an in d:
            score = (1, len(an))
        elif d in an:
            score = (1, len(d))
        else:
            continue
        if best is None or score > best:
            best = score
    return best


def _clause_specificity(c: str, aliases: list[str]) -> tuple[int, int] | None:
    """How confidently normalised clause id ``c`` identifies one of ``aliases``.

    Same shape as :func:`_doc_specificity` and for the same reason: clause
    matching has to stay bidirectional (an entry aliased "1.2" must still be
    found by a solver who cites the section by its heading, and an entry
    aliased "3" must still be found by "3.1"), but bidirectional prefixing
    means two entries in the SAME document can both relate to one citation.
    Where a document numbers its sub-clauses, "3.2" is an exact hit on the
    entry that owns 3.2 and only a prefix hit on the entry that owns 3, and
    the exact hit must win -- otherwise the sub-clause entry is unmatchable by
    anyone, including the gold, and being HARD it forfeits objective credit on
    every item it binds. Callers rank entries on (document, clause)
    specificity together.
    """
    best: tuple[int, int] | None = None
    if not c:
        return None
    for a in aliases:
        an = _norm_clause(a)
        if not an:
            continue
        if c == an:
            score = (2, len(an))
        elif c.startswith(an):
            score = (1, len(an))
        elif an.startswith(c):
            score = (1, len(c))
        else:
            continue
        if best is None or score > best:
            best = score
    return best


@dataclass
class MapEntry:
    """One requirement the grader expects to find registered."""

    req_id: str
    tier: str                       # "hard" / "soft" -- drives the B8 forfeit
    documents: list[str]            # accepted document names (aliases)
    clauses: list[str]              # accepted clause/table ids (aliases)
    value: float | None = None      # expected numeric value, None if not numeric
    tol: float = 0.0                # absolute tolerance on the value
    unit: str = ""
    binds: list[str] = field(default_factory=list)   # item ids this requirement binds

    def doc_specificity(self, doc: str) -> tuple[int, int] | None:
        return _doc_specificity(_norm(doc), self.documents)

    def clause_specificity(self, clause: str) -> tuple[int, int] | None:
        return _clause_specificity(_norm_clause(clause), self.clauses)

    def clause_ok(self, clause: str) -> bool:
        return self.clause_specificity(clause) is not None

    def matches(self, doc: str, clause: str) -> bool:
        """True if doc and clause both match at all, regardless of how
        specifically. Kept for convenience/back-compat; score_register uses
        doc_specificity directly to resolve entry/distractor ambiguity."""
        return self.doc_specificity(doc) is not None and self.clause_ok(clause)

    def value_ok(self, v) -> bool:
        if self.value is None:
            return True
        try:
            return abs(float(v) - self.value) <= self.tol
        except (TypeError, ValueError):
            return False


@dataclass
class Distractor:
    """A row that should NOT be filed: a superseded revision, an unrelated sheet,
    a clause that does not exist. Only these count against precision (B11)."""

    label: str
    documents: list[str]
    clauses: list[str] = field(default_factory=list)

    def doc_specificity(self, doc: str) -> tuple[int, int] | None:
        return _doc_specificity(_norm(doc), self.documents)

    def clause_ok(self, clause: str) -> bool:
        if not self.clauses:
            return True
        c = _norm_clause(clause)
        return any(_norm_clause(a) == c for a in self.clauses)

    def matches(self, doc: str, clause: str) -> bool:
        """True if doc and clause both match at all, regardless of how
        specifically. Kept for convenience/back-compat; score_register uses
        doc_specificity directly to resolve entry/distractor ambiguity."""
        return self.doc_specificity(doc) is not None and self.clause_ok(clause)


def score_register(rows: list[dict], entries: list[MapEntry],
                   distractors: list[Distractor] | None = None,
                   recall_floor: float = 0.0) -> dict:
    """Score a submitted register.

    ``rows`` are dicts with (at least) ``document``, ``clause``, ``value``.
    Returns recall, value agreement, the wrong-row count, and -- the part the
    score depends on -- the set of HARD requirements that were NOT registered,
    whose bound items forfeit their objective credit (B8).
    """
    distractors = distractors or []
    matched: dict[str, dict] = {}
    wrong_rows: list[dict] = []

    for r in rows:
        doc = str(r.get("document", ""))
        clause = str(r.get("clause", r.get("clause_id", r.get("table", ""))))

        # Bidirectional containment means the SAME doc string can legitimately
        # overlap both a real entry's alias and a distractor's alias (e.g. a
        # superseded "CTP-04 rev B" contains the entry's short "CTP-04"
        # alias). Neither "distractors win" nor "entries win" nor "whichever
        # list is checked first" resolves that correctly in general -- collect
        # every candidate from BOTH lists and let the most SPECIFIC alias
        # match win (B8/B11). A genuine tie goes to the entry: precision
        # penalises what the solver got wrong, not an ambiguous citation.
        # Two entry rankings are needed, not one. `best_entry` is the entry the
        # row is credited to and needs BOTH document and clause to relate, and
        # ranks on the pair so that a sub-clause entry beats the parent-clause
        # entry that merely prefixes it. `best_entry_doc` is the strongest
        # DOCUMENT match over every entry whether or not its clause relates,
        # and exists because the clause gate must not hand the row to a
        # distractor: clause 8 of CTP-04 is real and citable (the map's own
        # family_sources sends solvers there) but no entry indexes it, and
        # dropping those entries from the pool would let the superseded-revision
        # distractor claim an exact "CTP-04" citation by forfeit -- penalising
        # exactly the thoroughness B11 exists to protect.
        best_entry: tuple[tuple[tuple[int, int], tuple[int, int]], MapEntry] | None = None
        best_entry_doc: tuple[int, int] | None = None
        for e in entries:
            spec = e.doc_specificity(doc)
            if spec is None:
                continue
            if best_entry_doc is None or spec > best_entry_doc:
                best_entry_doc = spec
            cspec = e.clause_specificity(clause)
            if cspec is None:
                continue
            key = (spec, cspec)
            if best_entry is None or key > best_entry[0]:
                best_entry = (key, e)

        best_distractor: tuple[tuple[int, int], Distractor] | None = None
        for dstr in distractors:
            spec = dstr.doc_specificity(doc)
            if spec is not None and dstr.clause_ok(clause) and (best_distractor is None or spec > best_distractor[0]):
                best_distractor = (spec, dstr)

        if best_entry is not None and (best_distractor is None or best_entry[0][0] >= best_distractor[0]):
            hit = best_entry[1]
            # keep the best row per requirement: a value-correct row beats a value-wrong one
            ok = hit.value_ok(r.get("value"))
            prev = matched.get(hit.req_id)
            if prev is None or (ok and not prev["value_ok"]):
                matched[hit.req_id] = {"row": r, "value_ok": ok}
        elif best_distractor is not None and (best_entry_doc is None
                                              or best_entry_doc < best_distractor[0]):
            wrong_rows.append({"row": r, "why": f"distractor: {best_distractor[1].label}"})
        # Anything else is EXTRA, not WRONG -- neutral (B11). That covers a row
        # citing a real document at a clause this map does not index, which is
        # thoroughness, not error.

    n = len(entries)
    recall = len(matched) / n if n else 0.0
    value_agreement = (sum(1 for m in matched.values() if m["value_ok"]) / n) if n else 0.0

    unregistered_hard = [e for e in entries if e.tier == "hard" and e.req_id not in matched]
    forfeits: dict[str, list[str]] = {}
    for e in unregistered_hard:
        for item in (e.binds or ["*"]):
            forfeits.setdefault(item, []).append(e.req_id)

    return {
        "n_expected": n,
        "n_matched": len(matched),
        "recall": round(recall, 4),
        "value_agreement": round(value_agreement, 4),
        "n_rows_submitted": len(rows),
        "n_wrong_rows": len(wrong_rows),
        "wrong_rows": wrong_rows[:20],
        "recall_floor": recall_floor,
        "recall_floor_met": recall >= recall_floor,
        "unregistered_hard": [e.req_id for e in unregistered_hard],
        "forfeits_by_item": forfeits,
        "matched": sorted(matched),
    }
