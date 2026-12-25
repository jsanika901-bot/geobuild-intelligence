#!/usr/bin/env python3
"""Score the solver's constraint_register.xlsx against register_map.json.

ONE ROW STATES ONE REQUIREMENT. A row is credited with at most one requirement, and a row that
cites several clauses at once, or carries a list of unrelated values, is a shotgun row: it is
counted against precision instead. The register is
the mechanism that makes corpus navigation a measured property; it has to cost something to
fake.

A family counts as REGISTERED when at least one of its requirement rows is matched on
document + clause (+ value where the requirement defines one).  Matching is robust to naming:
document titles, file names and clause formats are matched against the map's alias lists,
and a clause matches its sub-clauses (`5` matches `5.2`).

A requirement accepts EVERY shipped document that states its rule, not just the one the gold
register happens to cite: the corpus states most rules in several places.  Each source may also
override the requirement's `values` - `values: null` waives them - because the alternative
statement is often qualitative where the primary one carries a number, and numbers are matched
whether the row writes them as digits or as words ("a safety factor of two").

PRECISION: precision counts only rows that should NOT have been filed — a row that cites a cancelled / superseded / out-of-scope document as a governing
source without saying so, or a row whose document resolves to nothing in the shipped corpus at
all (a fabricated source).  Extra rows that cite a real corpus document are NEUTRAL, so a
thorough register is never punished for being long.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import openpyxl

HERE = Path(__file__).resolve().parent
REGISTER_COLUMNS = ["req_id", "document", "clause", "requirement", "value", "unit", "kind",
                    "applies_to", "resolution"]
SCAN_CAP = 400          # hard scan bound: never read an unbounded register


def _norm(s) -> str:
    if s is None:
        return ""
    s = str(s).lower().replace("§", " ").replace("&", " and ")
    s = re.sub(r"[_/\\,;:()\[\]{}\"'*]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _norm_clause(s) -> str:
    s = _norm(s)
    s = re.sub(r"\b(section|sec|paragraph|para|clause|cl|part|pt|item|no|table|figure|fig|page|pp?)\b\.?",
               " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _alias_hit(alias: str, text: str, clause_mode: bool = False) -> bool:
    a = _norm_clause(alias) if clause_mode else _norm(alias)
    if not a or not text:
        return False
    if re.fullmatch(r"[\d. %-]+", a):
        # a numeric alias matches itself and its sub-numbers ("5" matches "5.2", "1609" matches
        # "1609.3.3") but never a longer number ("130" never matches "1300")
        return re.search(r"(?<![\d.])" + re.escape(a.strip()) + r"(?![\d])", text) is not None
    return a in text


WORD_NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}


def _numbers(*cells):
    """Every number a row states, digits or words.  The sources spell small integers out - "a
    safety factor of two", "no more than TWO distinct membrane SKUs", "the 80th percentile" - and
    a row that transcribes the source must match the requirement's value cell."""
    out = []
    for v in cells:
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, (int, float)) and math.isfinite(float(v)):
            out.append(float(v))
            continue
        s = str(v).replace(",", "").replace("$", "")
        s = s.replace("+/-", " ").replace("±", " ")
        s = re.sub(r"(?<=\d)\s*[-–—]\s*(?=\d)", " ", s)
        for m in re.finditer(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", s):
            try:
                out.append(float(m.group(0)))
            except ValueError:
                pass
        for w, n in WORD_NUMBERS.items():
            if re.search(r"\b" + w + r"\b", s.lower()):
                out.append(float(n))
    return out


def _load_rows(xlsx: Path):
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    fallback = None
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        hdr_i, hmap = None, None
        for i, r in enumerate(rows[:20]):
            cells = [_norm(c) for c in r]
            hits = {col: cells.index(_norm(col)) for col in REGISTER_COLUMNS if _norm(col) in cells}
            if len(hits) >= 4:
                hdr_i, hmap = i, hits
                break
        if hdr_i is None:
            if fallback is None:
                cand = [r for r in rows if r and r[0] is not None
                        and re.match(r"(?i)^\s*(rq|req|r)[-_ ]?\d+\s*$", str(r[0]))]
                if len(cand) >= 5:
                    fallback = [{col: (r[j] if j < len(r) else None)
                                 for j, col in enumerate(REGISTER_COLUMNS)} for r in cand]
            continue
        out = []
        for r in rows[hdr_i + 1:]:
            d = {col: (r[j] if j < len(r) else None) for col, j in hmap.items()}
            if any(v is not None and str(v).strip() != "" for v in d.values()):
                out.append(d)
        return out
    return fallback


def row_requirement_hits_scored(row, reqs) -> list:
    """The requirements one register row matches."""
    doc = _norm(row.get("document"))
    clause = _norm_clause(row.get("clause"))
    reqtext = _norm(row.get("requirement"))
    vals = _numbers(row.get("value")) + _numbers(row.get("requirement"))
    out = []
    for rq in reqs:
        tol = rq.get("tol_rel", 0.0)
        best_specificity = 0.0
        for src in rq["sources"]:
            if not any(_alias_hit(a, doc) for a in src["doc"]):
                continue
            # specificity: the longest clause alias this row actually matched.  A row that
            # names "6.2" matches the requirement whose source clause IS "6.2" ahead of one
            # that merely accepts "6" as a parent clause.
            hit_aliases = [a for a in src["clause"] if _alias_hit(a, clause, True)]
            cl_ok = bool(hit_aliases)
            if not cl_ok:
                hit_aliases = [a for a in src["clause"] if _alias_hit(a, reqtext)
                               and not re.fullmatch(r"[\d. %-]+", _norm(a))]
                cl_ok = bool(hit_aliases)
                if cl_ok:
                    best_specificity = max(best_specificity,
                                           max(len(_norm(a)) for a in hit_aliases) * 0.5)
            else:
                exact = [a for a in hit_aliases
                         if _norm_clause(a) == _norm_clause(clause)]
                best_specificity = max(best_specificity,
                                       (100.0 if exact else 0.0)
                                       + max(len(_norm(a)) for a in hit_aliases))
            if not cl_ok:
                continue
            # A SOURCE MAY OVERRIDE OR WAIVE THE REQUIREMENT'S VALUE CELL.  The corpus states most
            # rules in more than one shipped document, and the alternative statement is often
            # framed differently: qualitatively ("aggregate surfacing is not recommended") where
            # the primary source carries a number, or with a different number.  A row citing THAT
            # document, with THAT framing, is correct work and must match.  `values` absent on a
            # source => the requirement-level values apply; `values: null` => that source imposes
            # no value constraint.
            want = src["values"] if "values" in src else rq.get("values")
            if want and not any(any(abs(v - w) <= max(tol * abs(w), 1e-9) for w in want)
                                for v in vals):
                continue
            out.append((rq["id"], best_specificity))
            break
    return out


def row_requirement_hits(row, reqs) -> list:
    """The requirements one register row matches, most specific first."""
    scored = row_requirement_hits_scored(row, reqs)
    scored.sort(key=lambda t: -t[1])
    return [rid for rid, _s in scored]


CLAUSE_TOKEN = re.compile(r"\d+(?:[.\-]\d+)*")


CONTENT_STOP = {"the", "a", "an", "of", "to", "and", "in", "at", "for", "with", "on", "by",
                "is", "be", "or", "from", "not", "must", "shall", "as", "per", "this", "that"}


def _stem(w: str) -> str:
    """A crude stem, so that "corrections are priced from the price book" is recognised as
    stating "the price of an accepted correction".  Without it a register row that says the
    right thing in the wrong inflection goes unmatched."""
    for suf in ("ations", "ation", "ings", "ing", "ies", "ied", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            w = w[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
            break
    # A singular ending in -e and its plural or participle MUST reduce to the same stem.
    # Without this the table above stems "devices" to "devic" and leaves "device" alone, so a
    # row that says "replace the feeder devices" never matches a requirement that says
    # "feeder device".
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w


def _content_words(row) -> set:
    text = " ".join(_norm(row.get(c)) for c in ("requirement", "resolution", "value", "unit"))
    return {_stem(w) for w in re.split(r"[^a-z0-9.]+", text) if w and w not in CONTENT_STOP}


def _wants(rq) -> set:
    return {_stem(w) for w in re.split(r"[^a-z0-9.]+", _norm(rq.get("content", "")))
            if w and w not in CONTENT_STOP}


def _states_value(rows, rq) -> bool:
    if not rq.get("values"):
        return False
    tol = rq.get("tol_rel", 0.0)
    vals = []
    for row in rows:
        vals += _numbers(row.get("value")) + _numbers(row.get("requirement"))
    return any(any(abs(v - w) <= max(tol * abs(w), 1e-9) for w in rq["values"]) for v in vals)


def _states_content(row, rq) -> bool:
    """A register row must say what the requirement REQUIRES, not merely where it lives.  A
    row that matches on document and clause but states nothing of the rule is an index entry,
    not a register entry - and a register of index entries can be built from a directory
    listing without opening anything."""
    return _states_content_rows([row], rq)


def _states_content_rows(rows, rq) -> bool:
    """The same test, allowed to read SEVERAL rows that cite the same document.

    The corpus routinely states one rule across several clauses of one document - the price
    book states the price of an accepted correction over four separate notes - and a solver
    that mirrors that structure files one row per note.  Requiring any SINGLE row to carry
    enough of the rule would reject such faithful rows and leave the requirement
    unregistered.  Rows still
    credit at most one requirement each (check_register), so this loosens what counts as
    STATING a rule without loosening how much one row can claim."""
    if _states_value(rows, rq):
        return True
    words = set()
    for row in rows:
        words |= _content_words(row)
    want = _wants(rq)
    if not want:
        return len(words) >= 4
    return len(words & want) >= max(2, int(0.34 * len(want)))


ITEM_SEP = re.compile(r"[,;/]| and ")


def _n_items_bound(row) -> int:
    """How many items the row says its rule binds.  A rule with one value per item is ONE
    requirement, however many numbers it carries: "the resubmittal cycle is 26 days for SWBD-2,
    14 for T-2A, 14 for T-2B, 12 for PNL-2 and 10 for L2" states a single rule five times over.
    Counting its values as shotgunning would reject a correct, source-faithful row."""
    text = " ".join(str(row.get(c) or "") for c in ("applies_to", "requirement"))
    tags = set(re.findall(r"\b[A-Z][A-Z0-9]*-[A-Z0-9]+\b", text))          # SWBD-2, PNL-2, F-05
    if tags:
        return len(tags)
    parts = [p for p in ITEM_SEP.split(str(row.get("applies_to") or "")) if p.strip()]
    return len(parts)


def _shotgun(row) -> bool:
    """A row that cites more than two unrelated clauses, or lists more values than the rule
    could plausibly bind items, is not the statement of one requirement."""
    # "DB-1 duct position table, D11 and D12" is ONE clause of E-619
    # that names two ducts; counting D11 / D12 / DB-1 as three clause numbers would reject an honest
    # row.  Equipment and duct identifiers (a short letter group
    # and a number) are stripped before the clause numbers are counted.
    clause_text = re.sub(r"\b[a-z]{1,4}-?\d{1,3}[a-z]?\b", " ", _norm_clause(row.get("clause")))
    clauses = set(CLAUSE_TOKEN.findall(clause_text))
    if len(clauses) > 2:
        return True
    n_vals = len(set(_numbers(row.get("value"))))
    if n_vals > max(3, _n_items_bound(row)):
        return True
    return False


def check_register(xlsx, n_families, hard_families, all_families) -> dict:
    rm = json.loads((HERE / "register_map.json").read_text())
    reqs = rm["requirements"]
    corpus_aliases = []
    for _, al in rm.get("doc_aliases", {}).items():
        corpus_aliases.extend(al)
    corpus_aliases = sorted(set(corpus_aliases))
    fam_all = list(all_families)
    out = {"parsed": False, "matched": {f: False for f in fam_all}, "requirement_hits": {},
           "precision": 0.0, "recall_hard": 0.0, "recall_all": 0.0, "n_rows": 0,
           "bad_rows": 0, "neutral_rows": 0, "matched_rows": 0, "notes": []}
    if xlsx is None or not Path(xlsx).exists():
        out["notes"].append("constraint_register.xlsx missing")
        return out
    try:
        rows = _load_rows(Path(xlsx))
    except Exception as e:  # noqa: BLE001
        out["notes"].append(f"register unreadable: {type(e).__name__}")
        return out
    if rows is None:
        out["notes"].append("register header row not found (need the documented columns)")
        return out
    out["parsed"] = True
    rows = rows[:SCAN_CAP]
    out["n_rows"] = len(rows)
    hits = {r["id"]: False for r in reqs}
    bad = 0
    by_id = {rq["id"]: rq for rq in reqs}

    # --- pass 1: per-row candidates (document + clause + value), and the shotgun verdict
    shot = [_shotgun(row) for row in rows]
    cands = [([] if shot[i] else row_requirement_hits(row, reqs)) for i, row in enumerate(rows)]

    # --- pass 2: which rows STATE each requirement.  A single row that carries the rule
    # qualifies on its own; otherwise several rows citing the SAME document may state it
    # between them, which is how the corpus itself states several of these rules.
    states = {rid: set() for rid in by_id}
    for rid, rq in by_id.items():
        idx = [i for i in range(len(rows)) if rid in cands[i]]
        single = {i for i in idx if _states_content(rows[i], rq)}
        if single:
            states[rid] = single
            continue
        groups = {}
        for i in idx:
            groups.setdefault(_norm(rows[i].get("document")), []).append(i)
        for _doc, gi in groups.items():
            if len(gi) > 1 and _states_content_rows([rows[i] for i in gi], rq):
                states[rid] = set(gi)
                break

    # --- pass 3: assignment.  One row still credits at most ONE requirement.
    for i, row in enumerate(rows):
        doc = _norm(row.get("document"))
        row_matched = False
        shotgun = shot[i]
        if not shotgun:
            # one row, one requirement - and the row must STATE the requirement, not merely
            # point at where it lives; where it matches several equally (it cites a parent
            # clause), credit one that is not yet credited
            cand = [rid for rid in cands[i] if i in states[rid]]
            pick = next((rid for rid in cand if not hits.get(rid)), cand[0] if cand else None)
            if pick:
                hits[pick] = True
                row_matched = True
        # --- precision: only rows that should NOT have been filed count against it
        marker_text = " ".join(_norm(row.get(c)) for c in ("requirement", "resolution", "kind"))
        excused = any(m in marker_text for m in rm.get("non_governing_markers", []))
        is_distractor = any(_alias_hit(a, doc) for a in rm.get("distractor_docs", []))
        in_corpus = any(_alias_hit(a, doc) for a in corpus_aliases)
        # a document the corpus adopts by reference but does not ship is neither a match nor a
        # precision fault: citing it is correct practice
        tolerated = any(_alias_hit(a, doc) for a in rm.get("tolerated_docs", []))
        if shotgun or (is_distractor and not excused) or (not in_corpus and not is_distractor
                                                          and not tolerated):
            bad += 1
        elif row_matched:
            out["matched_rows"] += 1
        else:
            out["neutral_rows"] += 1
    out["bad_rows"] = bad
    out["requirement_hits"] = hits
    for rq in reqs:
        if hits[rq["id"]]:
            for f in rq["families"]:
                if f in out["matched"]:
                    out["matched"][f] = True
    out["precision"] = ((len(rows) - bad) / len(rows)) if rows else 0.0
    hard = [f for f in fam_all if f in set(hard_families)]
    out["recall_hard"] = sum(out["matched"][f] for f in hard) / len(hard) if hard else 0.0
    out["recall_all"] = sum(out["matched"][f] for f in fam_all) / len(fam_all) if fam_all else 0.0
    return out


if __name__ == "__main__":
    import sys
    from scoring import ALL_FAMILIES, HARD_FAMILIES, N_FAMILIES
    r = check_register(Path(sys.argv[1]), N_FAMILIES, HARD_FAMILIES, ALL_FAMILIES)
    r.pop("requirement_hits")
    print(json.dumps(r, indent=1))
