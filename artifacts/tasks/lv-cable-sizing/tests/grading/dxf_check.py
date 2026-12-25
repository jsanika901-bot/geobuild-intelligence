#!/usr/bin/env python3
"""Check the E-621 wire-schedule contract sheet (S03).

The sheet must parse as DXF, carry a title block naming the project and the sheet number, and
carry a schedule whose rows agree with wire_schedule.csv on the circuit designation and the
conductor size.  Text is read from TEXT, MTEXT and any table-like entity's content, in any
layer and any order, because a real sheet's text organisation is the drafter's choice.
"""
from __future__ import annotations

import re

import nm_model as M
import parse as P


def read_text(path) -> list:
    try:
        import ezdxf
        doc = ezdxf.readfile(str(path))
    except Exception:  # noqa: BLE001
        return []
    out = []
    for space in (doc.modelspace(), *[l for l in doc.layouts if l.name != "Model"]):
        try:
            for e in space:
                t = getattr(e.dxf, "text", None)
                if t is None and e.dxftype() == "MTEXT":
                    t = e.text
                if t:
                    out.append(str(t).replace("\\P", " ").replace("\\p", " "))
        except Exception:  # noqa: BLE001
            continue
    return out


def check(path, sched: dict, truth: dict) -> dict:
    if not path:
        return {"ok": False, "note": "E-621 sheet missing"}
    texts = read_text(path)
    if not texts:
        return {"ok": False, "note": "sheet has no readable text entities"}
    blob = " ".join(texts)
    flat = P.norm_key(blob)
    title_ok = ("e621" in flat and P.norm_key(truth["project"]["project_no"]) in flat)
    hits, checked = 0, 0
    for tag, r in sched.items():
        if tag not in truth["circuits"]:
            continue
        checked += 1
        size = P.norm_size(r.get("size"))
        if not size:
            continue
        pat = P.norm_key(tag)
        idx = flat.find(pat)
        if idx < 0:
            continue
        window = flat[idx: idx + 220]
        cands = {P.norm_key(size)}
        if size.endswith("kcmil"):
            cands.add(P.norm_key(size.replace(" kcmil", "")))
        if "/" in size:
            cands.add(P.norm_key(size.replace("/", "")))
        if any(c and c in window for c in cands):
            hits += 1
    agree = hits / max(1, checked)
    return {"ok": bool(title_ok and agree >= 0.8), "title_ok": title_ok,
            "row_agreement": round(agree, 3), "rows_checked": checked,
            "note": "" if title_ok else "title block does not name sheet E-621 and the project"}
