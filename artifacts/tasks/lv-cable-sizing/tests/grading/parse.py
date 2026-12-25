#!/usr/bin/env python3
"""Tolerant readers for the candidate's deliverables.

Every field the grader reads goes through a normaliser here, so that CORRECT work written
in a spelling the grader did not anticipate is not rejected.
"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

import nm_model as M

SIZE_CANON = {}
for _s in M.SIZES:
    SIZE_CANON[_s] = _s


def norm_key(s) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s or "").lower())


def norm_size(v) -> str | None:
    """Canonicalise a conductor trade size to one of nm_model.SIZES."""
    if v is None:
        return None
    s = str(v).strip().lower()
    s = s.replace("#", " ").replace("no.", " ").replace("awg", " ").replace("_", " ")
    s = s.replace("thousand circular mils", " kcmil ")
    s = re.sub(r"kcmils?|mcm\b|kcm\b", " kcmil ", s)
    s = re.sub(r"(?<!k)cmils?\b", " cmil ", s)
    s = s.replace(",", "")
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return None
    m = re.match(r"^(\d+)\s*/\s*0$", s)                       # 4/0
    if m and 1 <= int(m.group(1)) <= 4:
        return f"{m.group(1)}/0"
    if re.fullmatch(r"0{1,4}", s):                            # 0000
        return f"{len(s)}/0" if len(s) > 1 else "1/0"
    m = re.match(r"^([1-4])\s*[-\u2013\u2014]\s*0$", s)          # 4-0 (the dash is required:
    if m:                                                    # "10" is #10 AWG, not 1/0)
        return f"{m.group(1)}/0"
    m = re.match(r"^([\d.]+)\s*kcmil$", s)
    if m:
        n = float(m.group(1))
        cand = f"{int(round(n))} kcmil"
        return cand if cand in SIZE_CANON else None
    m = re.match(r"^([\d.]+)\s*cmil$", s)
    if m:
        n = float(m.group(1))
        for k in M.SIZES:
            if abs(M.awg_cmil(k) - n) / max(1.0, M.awg_cmil(k)) < 0.02:
                return k
        return None
    m = re.match(r"^(\d+)$", s)
    if m:
        n = int(m.group(1))
        if n >= 200:                                          # bare "250" means 250 kcmil
            cand = f"{n} kcmil"
            return cand if cand in SIZE_CANON else None
        return str(n) if str(n) in SIZE_CANON else None
    return None


def norm_material(v) -> str | None:
    s = norm_key(v)
    if not s:
        return None
    if s.startswith("cu") or "copper" in s:
        return "CU"
    if s.startswith("al") or "alum" in s or s.startswith("aa8000") or s.startswith("1350"):
        return "AL"
    return None


def num(v, default=None):
    """Read a number written any plausible way: 1,234 / 97.5 A / 2.15 % / (3.2) / 1.2e3."""
    if v is None:
        return default
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("$", "")
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    # trade sizes and dimensions are written as mixed numbers: 3/4, 1-1/4, 2 1/2
    m = re.match(r"^\s*(?:(\d+)\s*[-\s]\s*)?(\d+)\s*/\s*(\d+)[\s a-zA-Z.\"\u2019\u201d']*$", s)
    if m and int(m.group(3)) != 0:
        whole = float(m.group(1) or 0)
        x = whole + float(m.group(2)) / float(m.group(3))
        return -x if neg else x
    m = re.search(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", s)
    if not m:
        return default
    try:
        x = float(m.group(0))
    except ValueError:
        return default
    return -x if neg else x


def norm_bool(v):
    s = norm_key(v)
    if s in ("y", "yes", "true", "t", "1", "applied", "x"):
        return True
    if s in ("n", "no", "false", "f", "0", "notapplied", "none"):
        return False
    return None


LEADIN = re.compile(r"^(circuit|ckt|feeder|branch|circ|no|number|tag|id)\b[.:# ]*", re.I)


def norm_tag(v) -> str:
    """Circuit designations: SE-1 / SE1 / se_01 / 'Circuit F-05' / ' SE - 1' all normalise."""
    s = str(v or "").strip().upper()
    prev = None
    while prev != s:                      # strip any number of lead-in words
        prev = s
        s = LEADIN.sub("", s).strip()
    m = re.match(r"^([A-Z]{1,4})\s*[-_ ]?\s*0*(\d{1,3})", s)
    if not m:
        m = re.search(r"\b([A-Z]{1,4})\s*[-_ ]?\s*0*(\d{1,3})\b", s)
    if not m:
        return s
    return f"{m.group(1)}-{int(m.group(2)):02d}" if m.group(1) in ("B", "F") \
        else f"{m.group(1)}-{int(m.group(2))}"


_DUCT_ID = re.compile(r"(?<![A-Z0-9])([A-Z]{1,2})[\s-]*0*(\d{1,3})(?![A-Z0-9])")
_DUCT_RANGE = re.compile(r"(?<![A-Z0-9])([A-Z]{1,2})\s*0*(\d{1,3})\s*(?:-|\u2013|\u2014|TO|THRU|THROUGH)"
                         r"\s*\1?\s*0*(\d{1,3})(?![A-Z0-9])")
_BANK_LABEL = re.compile(r"\bD\.?B\.?\s*[-_ ]?\s*\d+\b|\bDUCT\s*BANK\s*\d*\b|\bBANK\s*\d*\b"
                         r"|\bDUCTS?\b|\bSET\s*\d+\b|\bPOSITIONS?\b")


def norm_duct(v, expand_ranges: bool = True) -> list:
    """Duct ids from a cell written any plausible way.

    Cells an engineer would naturally write - "DB-1: D1, D2", "DB-2/E1; DB-2/E2", "duct D5 and
    duct D6" - are read as follows: the
    bank label and filler words are removed, a range "D1-D4" / "D1 to D4" is expanded, and only
    tokens shaped like a duct id (one or two letters + a number) are kept.  An id that is not a
    duct of the bank is KEPT - F17 must fail on it - and evaluate.duct_thermal ignores it."""
    if v is None:
        return []
    if isinstance(v, dict):
        v = list(v.values())
    if isinstance(v, (list, tuple)):
        out = []
        for it in v:
            for d in norm_duct(it, expand_ranges):
                if d not in out:
                    out.append(d)
        return out
    s = _BANK_LABEL.sub(" ", str(v).upper())
    out = []
    # "D4 - D8" is a RANGE or two ducts joined by a dash; the caller that knows the set count
    # (cable_check.choices_from) decides, by asking for both readings

    def add(letter, n):
        d = f"{letter}{int(n)}"
        if d not in out:
            out.append(d)

    def expand(m):
        lo, hi = int(m.group(2)), int(m.group(3))
        if lo <= hi <= lo + 24:
            for n in range(lo, hi + 1):
                add(m.group(1), n)
            return " "
        return m.group(0)
    if expand_ranges:
        s = _DUCT_RANGE.sub(expand, s)
    for m in _DUCT_ID.finditer(s):
        add(m.group(1), m.group(2))
    return out


COLUMN_ALIASES = {
    "circuit": ["circuit", "circuitdesignation", "circuitid", "circuittag", "tag", "id",
                "circuitno", "circuitnumber", "designation", "feeder", "ckt"],
    "install": ["installclass", "install", "installation", "installationclass", "installtype",
                "installationmethod", "method", "wiringmethod", "raceway type", "racewaytype"],
    "length": ["lengthft", "length", "circuitlengthft", "circuitlength", "routelengthft",
               "routelength", "conductorlengthft", "lengthfeet", "lengthoneway", "lft"],
    "sets": ["sets", "nsets", "numberofsets", "parallelsets", "setsparallel", "qtysets",
             "runs", "parallelruns", "numberofparallelsets", "conductorsperphase",
             "noofsets", "nooofruns", "noofruns", "numberofruns", "qtyofsets", "setqty",
             "parallelconductors", "sets parallel", "no of sets", "number of parallel runs"],
    "size": ["size", "conductorsize", "phaseconductorsize", "phasesize", "awgkcmil", "awg",
             "conductor", "phaseconductor", "sizeawgkcmil", "wiresize"],
    "material": ["material", "conductormaterial", "phaseconductormaterial", "metal",
                 "conductormetal", "cual", "cuoral"],
    "egc": ["egcsize", "egc", "groundsize", "equipmentgroundingconductor", "groundingconductor",
            "equipmentgroundingconductorsize", "ground", "groundwire", "egcawg"],
    "raceway_trade": ["racewaytradein", "racewaytradesize", "conduittradesize", "conduitsize",
                      "tradesize", "conduit", "racewaysize", "conduittradein"],
    "ducts": ["ductids", "ducts", "ductassignment", "duct", "ductposition", "ductpositions",
              "ductno", "ductnumbers"],
    "design_current": ["designcurrenta", "designcurrent", "ampacitydesigncurrent",
                       "requiredampacitya", "requiredampacity", "sizingcurrenta",
                       "sizingcurrent", "designloada", "ampacityloada", "ampacitycurrent"],
    "corrected_ampacity": ["correctedampacitya", "correctedampacity", "ampacitya", "ampacity",
                           "allowableampacitya", "allowableampacity", "correctedampacitytotal",
                           "ampacitytotala", "totalampacitya", "adjustedampacity"],
    "vd_load": ["vdloada", "vdload", "voltagedroploada", "voltagedropload", "vdcurrenta",
                "vdcurrent", "voltagedropcurrenta", "voltagedropcurrent", "vdloadamps"],
    "vd_pct": ["vdpct", "vd", "voltagedroppct", "voltagedrop", "voltagedroppercent",
               "circuitvdpct", "vdpercent", "voltagedropofcircuit", "vdcircuitpct"],
    "cum_vd_pct": ["cumulativevdpct", "cumvdpct", "cumulativevoltagedroppct",
                   "cumulativevoltagedrop", "totalvdpct", "cumulativevd", "vdcumulativepct",
                   "cumulativevoltagedroppercent", "totalvoltagedroppct"],
    "ambient": ["ambientc", "ambient", "ambienttemperaturec", "ambienttemperature", "tac",
                "designambientc", "ambienttempc"],
    "ccc": ["ccc", "currentcarryingconductors", "ncc", "nccc", "currentcarrying",
            "numberofcurrentcarryingconductors", "ccconductors"],
    "governing": ["governingconstraint", "governing", "governingrequirement", "governedby",
                  "controllingconstraint", "basisofselection", "governingcriterion",
                  "governingfamily"],
}


def _tokens(s) -> set:
    s = re.sub(r"[^a-z0-9]+", " ", str(s or "").lower())
    s = re.sub(r"\b(the|of|a|no|nos|num|qty|per|in|for)\b", " ", s)
    return {t for t in s.split() if t}


_TOKEN_SYNONYM = {"amps": "a", "amperes": "a", "amp": "a", "ampere": "a", "percent": "pct",
                  "pc": "pct", "feet": "ft", "foot": "ft", "ampacities": "ampacity",
                  "conductors": "conductor", "sizes": "size", "circuits": "circuit",
                  "temperature": "temp", "temperatures": "temp", "number": "n",
                  "parallel": "sets", "runs": "sets", "run": "sets", "cu": "material",
                  "grounding": "ground", "eq": "", "degc": "c", "deg": ""}


def _canon_tokens(s) -> set:
    out = set()
    for t in _tokens(s):
        t = _TOKEN_SYNONYM.get(t, t)
        if t:
            out.add(t)
    return out


def map_columns(header: list) -> dict:
    """Match each field to a column.  Exact alias first, then a token-overlap score, so a
    header the alias list never anticipated ("No. of Sets", "Number of Parallel Runs") still
    finds its field instead of silently defaulting."""
    idx = {}
    taken = set()
    normed = [norm_key(h) for h in header]
    for field, aliases in COLUMN_ALIASES.items():
        for a in aliases:
            key = norm_key(a)
            if key in normed and normed.index(key) not in taken:
                idx[field] = normed.index(key)
                taken.add(idx[field])
                break
    for field, aliases in COLUMN_ALIASES.items():
        if field in idx:
            continue
        want = [_canon_tokens(a) for a in aliases]
        best, best_score = None, 0.0
        for i, h in enumerate(header):
            if i in taken:
                continue
            ht = _canon_tokens(h)
            if not ht:
                continue
            for w in want:
                if not w:
                    continue
                inter = len(ht & w)
                if not inter:
                    continue
                score = inter / len(ht | w)
                if score > best_score:
                    best, best_score = i, score
        if best is not None and best_score >= 0.45:
            idx[field] = best
            taken.add(best)
    return idx


def read_schedule(path) -> tuple:
    """-> ({tag: rowdict}, note).  Accepts CSV with any column order and any of the aliases."""
    if not path:
        return {}, "wire_schedule.csv missing"
    try:
        raw = Path(path).read_bytes().decode("utf-8-sig", errors="replace")
    except Exception as e:  # noqa: BLE001
        return {}, f"unreadable: {type(e).__name__}"
    # Pick the dialect that actually reads the file, not the one a sniffer guesses: a cell
    # holding "D1;D2" is enough to make the sniffer choose ";" and shred every row.
    candidates = [csv.excel]
    try:
        candidates.append(csv.Sniffer().sniff(raw[:4000], delimiters=",;\t|"))
    except Exception:  # noqa: BLE001
        pass
    for d in (";", "\t", "|"):
        class _D(csv.excel):
            delimiter = d
        candidates.append(_D)
    best, best_rows, best_n = None, None, -1
    for d in candidates:
        try:
            rows = [r for r in csv.reader(io.StringIO(raw), d) if any(str(c).strip() for c in r)]
        except Exception:  # noqa: BLE001
            continue
        if not rows:
            continue
        n = max((len(map_columns(r)) for r in rows[:8]), default=0)
        if n > best_n:
            best, best_rows, best_n = d, rows, n
    rows = best_rows or []
    if not rows:
        return {}, "empty"
    head_i = 0
    for i, r in enumerate(rows[:8]):
        if map_columns(r).get("circuit") is not None and map_columns(r).get("size") is not None:
            head_i = i
            break
    idx = map_columns(rows[head_i])
    if "circuit" not in idx:
        return {}, "no circuit column found"
    out = {}
    for r in rows[head_i + 1:]:
        if len(r) <= idx["circuit"]:
            continue
        tag = norm_tag(r[idx["circuit"]])
        if not tag or tag in out:
            continue
        d = {}
        for f, i in idx.items():
            d[f] = r[i] if i < len(r) else None
        out[tag] = d
    return out, f"{len(out)} rows, columns matched: {sorted(idx)}"


def read_json(path) -> tuple:
    if not path:
        return None, "calc_book.json missing"
    try:
        txt = Path(path).read_text(encoding="utf-8", errors="replace")
        m = re.search(r"\{.*\}", txt, re.S)
        return json.loads(m.group(0) if m else txt), ""
    except Exception as e:  # noqa: BLE001
        return None, f"calc_book.json unparseable: {type(e).__name__}"


# ---------------------------------------------------------------- calc_book.xlsx
# The calculation front sheet is a workbook of three sheets.  It is read into the SAME dict the
# calc_book.json gives:
#   front_sheet      parameter | value | unit | source_document | clause   -> {parameter: value}
#   duct_assignment  circuit | set | duct                                  -> duct_assignment
#   cost_ledger      line | quantity | unit | material_usd | labor_usd | amount_usd (+ total)
#                                                                          -> cost, total_usd
BOOK_MAX_SHEETS = 20
BOOK_MAX_ROWS = 2000            # bounded reads
BOOK_MAX_COLS = 40
_SHEET_ALIASES = {
    "front": ("frontsheet", "front", "calcfrontsheet", "calculationfrontsheet", "parameters",
              "parameter", "calcbook", "basis", "inputs"),
    "ducts": ("ductassignment", "ductassignments", "ducts", "duct", "ductbank", "ductplan"),
    "ledger": ("costledger", "ledger", "cost", "costs", "costsummary", "estimate"),
}
_SHEET_KEYWORDS = {"front": ("front", "param"), "ducts": ("duct",), "ledger": ("ledger", "cost")}
_FRONT_COLS = {"parameter": ("parameter", "param", "parameters", "name", "key", "item"),
               "value": ("value", "values", "designvalue", "val"),
               "unit": ("unit", "units"),
               "document": ("sourcedocument", "source", "document", "sourcedoc", "doc"),
               "clause": ("clause", "section", "reference", "ref")}
_DUCT_COLS = {"circuit": ("circuit", "ckt", "tag", "circuitid", "circuittag", "feeder"),
              "set": ("set", "setno", "setnumber", "parallelset", "sets"),
              "duct": ("duct", "ductid", "ductids", "ducts", "ductno", "position")}
_LEDGER_COLS = {"line": ("line", "item", "description", "lineitem", "component"),
                "quantity": ("quantity", "qty"),
                "unit": ("unit", "units"),
                "material": ("materialusd", "material", "materials", "materialsusd",
                             "materialcostusd", "materialcost"),
                "labor": ("laborusd", "labourusd", "labor", "labour", "laborcostusd",
                          "labourcostusd", "laborcost", "labourcost"),
                "amount": ("amountusd", "amount", "totalusd", "total", "installedusd",
                           "installed", "costusd", "cost", "extendedusd", "extension")}


def _sheet_rows(ws) -> list:
    rows = []
    for i, r in enumerate(ws.iter_rows(values_only=True)):
        if i >= BOOK_MAX_ROWS:
            break
        r = list(r[:BOOK_MAX_COLS])
        if any(c is not None and str(c).strip() != "" for c in r):
            rows.append(r)
    return rows


def _header(rows: list, cols: dict, need: tuple) -> tuple:
    """-> (index of the header row, {field: column}) or (None, {})."""
    for i, r in enumerate(rows[:15]):
        keys = [norm_key(c) for c in r]
        hit = {}
        for f, aliases in cols.items():
            for a in aliases:
                if a in keys and keys.index(a) not in hit.values():
                    hit[f] = keys.index(a)
                    break
        if all(n in hit for n in need):
            return i, hit
    return None, {}


def _cell(r: list, j):
    return r[j] if j is not None and j < len(r) else None


def _is_total(v) -> bool:
    k = norm_key(v)
    return k.startswith(("total", "grandtotal", "packagetotal", "sum")) or k.endswith("total")


def read_calc_book(path) -> tuple:
    """-> (book dict | None, note).  Never raises: a workbook that cannot be read is a missing
    calculation book, and the families that need it fail on their own."""
    if not path:
        return None, "calc_book.xlsx missing"
    if str(path).lower().endswith(".json"):
        book, note = read_json(path)
        if isinstance(book, dict):
            book["_format"] = "json"
            return book, "calc_book.json read; the deliverable is calc_book.xlsx"
        return None, note
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        sheets = {}
        for ws in wb.worksheets[:BOOK_MAX_SHEETS]:
            sheets[ws.title] = _sheet_rows(ws)
        wb.close()
    except Exception as e:  # noqa: BLE001
        return None, f"calc_book.xlsx unreadable: {type(e).__name__}"
    found = {}
    for kind, aliases in _SHEET_ALIASES.items():                 # exact names first
        for title in sheets:
            if norm_key(title) in aliases and title not in found.values():
                found[kind] = title
                break
    for kind, kws in _SHEET_KEYWORDS.items():                    # then by keyword
        if kind in found:
            continue
        for title in sheets:
            if title not in found.values() and any(k in norm_key(title) for k in kws):
                found[kind] = title
                break
    book, notes = {"_format": "xlsx"}, []

    rows = sheets.get(found.get("front"), [])
    hi, col = _header(rows, _FRONT_COLS, ("parameter", "value"))
    body = rows[hi + 1:] if hi is not None else rows
    pj, vj = (col["parameter"], col["value"]) if hi is not None else (0, 1)
    sources = []
    for r in body:
        k = _cell(r, pj)
        if k is None or str(k).strip() == "" or isinstance(k, (int, float)):
            continue
        key = str(k).strip()
        if key in book:
            continue
        book[key] = _cell(r, vj)
        sources.append([key, _cell(r, col.get("document")), _cell(r, col.get("clause"))])
    book["_front_sources"] = sources
    if not rows:
        notes.append("front_sheet not found")

    rows = sheets.get(found.get("ducts"), [])
    hi, col = _header(rows, _DUCT_COLS, ("circuit", "duct"))
    if hi is not None:
        per = {}
        for n, r in enumerate(rows[hi + 1:]):
            tag = _cell(r, col["circuit"])
            ducts = norm_duct(_cell(r, col["duct"]))
            if tag is None or not ducts:
                continue
            order = num(_cell(r, col.get("set")), default=None)
            per.setdefault(norm_tag(tag), []).append((order if order is not None else 1e6 + n,
                                                      n, ducts))
        da = {}
        for tag, items in per.items():
            da[tag] = [d for _o, _n, ds in sorted(items, key=lambda t: (t[0], t[1])) for d in ds]
        if da:
            book["duct_assignment"] = da
    elif rows:
        notes.append("duct_assignment header not found")

    rows = sheets.get(found.get("ledger"), [])
    hi, col = _header(rows, _LEDGER_COLS, ("line", "amount"))
    if hi is not None:
        lines, total = [], None
        for r in rows[hi + 1:]:
            name = _cell(r, col["line"])
            rec = {"line": str(name or "").strip(),
                   "material_usd": num(_cell(r, col.get("material"))),
                   "labor_usd": num(_cell(r, col.get("labor"))),
                   "amount_usd": num(_cell(r, col["amount"]))}
            if _is_total(name):
                total = rec
            elif rec["line"]:
                lines.append(rec)

        def colsum(k):
            v = [ln[k] for ln in lines if ln[k] is not None]
            return sum(v) if v else None
        total = total or {}
        # a total written as a formula has no stored value: fall back to the sum of the lines
        cost = {"lines": lines}
        for k in ("material_usd", "labor_usd", "amount_usd"):
            cost[k] = total.get(k) if total.get(k) is not None else colsum(k)
        book["cost"] = cost
        if book.get("total_usd") is None and cost["amount_usd"] is not None:
            book["total_usd"] = cost["amount_usd"]
    elif rows:
        notes.append("cost_ledger header not found")
    if len(book) <= 2:
        return None, "calc_book.xlsx carries no readable sheet"
    return book, "; ".join(notes)


def get(d: dict, *names, default=None):
    """Fetch a key from a dict by any of several spellings, at the top level or one level in."""
    if not isinstance(d, dict):
        return default
    flat = {norm_key(k): v for k, v in d.items()}
    for n in names:
        if norm_key(n) in flat:
            return flat[norm_key(n)]
    for v in d.values():
        if isinstance(v, dict):
            r = get(v, *names, default=None)
            if r is not None:
                return r
    return default
