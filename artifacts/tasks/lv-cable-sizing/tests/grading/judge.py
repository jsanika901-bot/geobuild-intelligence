#!/usr/bin/env python3
"""electrical / lv_cable_sizing - residual design-basis rubric: 3 binary, evidence-bound items judged by
an LLM (temperature 0) over the candidate's design_basis.md narrative. Every item
names where the evidence must come from and what a passing quote looks like; the judge must return
the verbatim quote with each verdict — a verdict without a quote scores 0. Every item carries a
value that is cross-checked programmatically against the pristine truth. Verdicts are cached by
candidate sha in grading/logs/judge_cache/. If the judge is unreachable, judge_status =
"unavailable" and the three families score 0 (they are SOFT; the run still grades)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / "logs" / "judge_cache"
MODEL = "claude-opus-5-5"
PROMPT_VERSION = "v1.1"

ITEMS = [
    ("J1", "The narrative states that the cumulative voltage-drop calculation is NOT restarted "
           "at the 208 V transformer K-13 - that the budget spent by the service and feeder "
           "conductors upstream of the transformer still counts against the load at the end of "
           "an LP-1 branch circuit - and gives the reason, namely that the restart applies only "
           "where the system is transformed from above the 1000 V threshold to below it, which "
           "K-13 is not. A basis that restarts the count at the transformer, or that is silent "
           "on the question, does not pass. Extract into value_number HOW MANY branch circuits "
           "are fed from LP-1 and therefore inherit that upstream budget.",
     "design_basis.md, voltage-drop narrative", "value_number"),
    ("J2", "The narrative explains the duct-bank assignment as a COUPLED thermal decision: that "
           "the losses of every loaded duct in DB-1 raise the temperature of the others, so "
           "adding a parallel set to one circuit lowers the ampacity available to the other "
           "circuits in the same bank, and it says how that trade was resolved for this design. "
           "A basis that assigns ducts without connecting the assignment to the ampacity of the "
           "other circuits in the bank does not pass. Extract into value_number HOW MANY ducts "
           "of DB-1 are available to this scope.",
     "design_basis.md, duct-bank narrative", "value_number"),
    ("J3", "The narrative states that the service-entrance conductors were sized to the AMPACITY "
           "OF THE MAIN BUS of the service equipment rather than to the rating of the device "
           "protecting them, and identifies that this is a deliberate departure from the "
           "ordinary rule that a conductor is sized to its overcurrent device. A basis that "
           "sizes the service to the main device rating, or that does not address the "
           "difference, does not pass. Extract into value_number the main bus ampacity used.",
     "design_basis.md, service-entrance narrative", "value_number"),
]

PROMPT = """You are a strict verification judge for an engineering deliverable. You are given the
candidate's design-basis narrative. For each numbered item, decide whether the document contains
EXPLICIT evidence satisfying the item's rule. Rules:
* verdict true ONLY if a verbatim quote from the document proves the statement; copy that quote
  (<= 300 characters) into "quote". If you cannot quote it, verdict is false and quote is "".
* Extract the value the item asks for into value_number; null if absent. Numbers only.
* Judge ONLY from the document below. Do not reward intentions, only stated facts.
Return STRICT JSON only:
{{"J1": {{"verdict": true|false, "quote": "...", "value_number": null|number}},
  "J2": {{"verdict": true|false, "quote": "...", "value_number": null|number}},
  "J3": {{"verdict": true|false, "quote": "...", "value_number": null|number}}}}

## Items
{items}

## Candidate design_basis.md
{narrative}
"""

CALLER = r"""
import asyncio, json, sys, os
sys.path.insert(0, os.environ["JUDGE_CLIENT_REPO"])
from judgeclient.credentials import CredentialPool
from judgeclient.llm import generate_response
async def main():
    prompt = sys.stdin.read()
    pool = CredentialPool.judge_pool_from_env()
    r = await generate_response(pool=pool, logical_model=os.environ.get("JUDGE_MODEL", "claude-opus-5-5"),
                                messages=[{"role": "user", "content": prompt}], tools=None,
                                llm_response_timeout=280,
                                extra_args={"max_tokens": 4000, "temperature": 0})
    print(r.choices[0].message.content or "")
asyncio.run(main())
"""


def _find_repo():
    env = os.environ.get("JUDGE_CLIENT_REPO")
    if env and (Path(env) / "judgeclient" / "llm.py").exists():
        return Path(env)
    starts = [HERE]
    fer = os.environ.get("FRONTIER_ENGINEERING_ROOT")
    if fer:
        starts.append(Path(fer))
    for start in starts:
        p = start
        for _ in range(8):
            if (p / "judgeclient" / "llm.py").exists() and (p / ".venv" / "bin" / "python").exists():
                return p
            p = p.parent
    return None


def _sha(narrative: str) -> str:
    return hashlib.sha256((PROMPT_VERSION + "\x00" + narrative).encode()).hexdigest()


def _parse(text: str):
    try:
        start = text.index("{")
        end = text.rindex("}") + 1
        return json.loads(text[start:end])
    except Exception:  # noqa: BLE001
        return None


def judge_package(narrative: str, use_cache: bool = True, retries: int = 3) -> dict:
    r = _judge_once(narrative, use_cache)
    for _ in range(retries):
        if r.get("status") in ("unavailable", "parse_error"):
            r = _judge_once(narrative, use_cache)
        else:
            break
    return r


def _judge_once(narrative: str, use_cache: bool = True) -> dict:
    key = _sha(narrative)
    CACHE.mkdir(parents=True, exist_ok=True)
    cpath = CACHE / f"{key}.json"
    if use_cache and cpath.exists():
        try:
            d = json.loads(cpath.read_text())
            d["status"] = "cached"
            return d
        except Exception:  # noqa: BLE001
            pass
    repo = _find_repo()
    if repo is None:
        return {"status": "unavailable", "verdicts": {}, "note": "judgeclient repo not found"}
    items = "\n".join(f"{i}. [{iid}] {rule}\n   Evidence location: {loc}\n   Extract: {vk}"
                      for i, (iid, rule, loc, vk) in enumerate(ITEMS, 1))
    prompt = PROMPT.format(items=items, narrative=(narrative or "(missing)")[:60000])
    env = dict(os.environ, JUDGE_CLIENT_REPO=str(repo), JUDGE_CLIENT_DISABLE_APIKEYS="1", JUDGE_MODEL=MODEL)
    try:
        proc = subprocess.run([str(repo / ".venv" / "bin" / "python"), "-c", CALLER],
                              input=prompt, capture_output=True, text=True, timeout=340, env=env)
    except subprocess.TimeoutExpired:
        return {"status": "unavailable", "verdicts": {}, "note": "judge call timed out"}
    if proc.returncode != 0:
        return {"status": "unavailable", "verdicts": {}, "note": proc.stderr[-300:]}
    verdicts = _parse(proc.stdout)
    if not isinstance(verdicts, dict):
        return {"status": "parse_error", "verdicts": {}, "note": proc.stdout[-200:]}
    out = {"status": "ok", "verdicts": verdicts}
    cpath.write_text(json.dumps(out, indent=1))
    return out


def judge_families(judge_result: dict, truth: dict) -> dict:
    v = judge_result.get("verdicts", {})
    fams = {f: False for f in ("J1", "J2", "J3")}
    tj = truth["judge_targets"]

    def ok(iid):
        d = v.get(iid)
        return bool(isinstance(d, dict) and d.get("verdict") is True
                    and str(d.get("quote") or "").strip())
    for iid, key, tol in (("J1", "J1_value", 1e-6), ("J2", "J2_value", 1e-6),
                          ("J3", "J3_value", 1e-6)):
        if ok(iid):
            got = v[iid].get("value_number")
            fams[iid] = isinstance(got, (int, float)) and not isinstance(got, bool) and \
                abs(float(got) - tj[key]) <= max(tol * abs(tj[key]), 1e-9)
    return fams


if __name__ == "__main__":
    nar = Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else ""
    print(json.dumps(judge_package(nar, use_cache="--no-cache" not in sys.argv), indent=1))
