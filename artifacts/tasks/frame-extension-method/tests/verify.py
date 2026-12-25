#!/usr/bin/env python3
"""Grade a submission with the task's grader (/grader), in this verifier container: the grader checks the
deliverable's documents and may ask an LLM judge a few questions through a relay on the container's loopback.
reward = the grader's combined_score, 0 to 1 (0 unless the package is valid).

    python verify.py --submission <directory holding submission.zip, or the zip> [--out grade.json]

tests/test.sh runs it as root; the grader runs as the user `grader` with neither the judge's key nor network. The
judge is any OpenAI-compatible endpoint: JUDGE_BASE_URL, JUDGE_API_KEY and JUDGE_MODEL (default claude-opus-5-5). A
grader that fails on its own (it crashes, the judge does not answer) writes no grade and exits non-zero, so the task
is not measured rather than scored 0; what it left is in <out stem>.failed.json.
"""
from __future__ import annotations

import argparse
import http.client
import http.server
import json
import math
import os
import re
import secrets
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASK = "frame-extension-method"
LLM_JUDGE = False
SUBMISSION = "submission.zip"
RUNTIME = "/grader/runtime"               # where the image puts the judge transport (judgeclient/, .venv/)
GRADER_TIMEOUT_SEC = 3600                 # the grader's own time budget
# The one exec_status by which these graders report the deliverable itself unusable (gradelib's unpack; the
# runner's own verdict on a missing zip). An unreadable deliverable otherwise scores 0 with status ok, so every
# other status -- ERR_GRADE, ERR_EXEC, ERR_EXEC(rc=N), ERR_TIMEOUT, ERR_NO_CANDIDATE for the mounted zip -- is the
# grader itself failing.
CANDIDATE_STATUSES = ("ERR_NO_SUBMISSION",)
# judge_status values that say the in-grader judge answered, or was not asked because the submission
# lacks the document it reads (the graders' own gates: no basis / report, a package they reject). Every
# other value -- unavailable, parse_error, error: ..., ERR_*, disabled -- is the judge failing.
JUDGE_OK = ("ok", "cached", "cache", "no_basis", "skipped", "not_run")
JUDGE_OK_PREFIXES = ("not_applicable",)
# a model call that failed for want of capacity is sent again, inside the grader's own call timeout
RETRY_WAITS = (5, 10, 20, 40, 60, 60)
RETRY_BUDGET_SEC = 240
RETRYABLE_TYPES = ("RateLimit", "ServiceUnavailable", "InternalServerError", "Timeout", "APIConnectionError",
                   "Overloaded")
RETRYABLE_STATUS = (429, 500, 502, 503, 504, 529)
# a status code standing alone, not the digits of a token count ("215000 tokens")
RETRYABLE_TEXT = re.compile(r"(?<![0-9])(429|500|502|503|504|529)(?![0-9])|RESOURCE_EXHAUSTED|[Oo]verloaded|timed out")
# Thinking stays on; the allowance is sized so a
# full-length reply (~80 tokens/s) still arrives inside the graders' own 240-280 s call timeout.
JUDGE_THINKING_ALLOWANCE = 12000
# With LLM_JUDGE set, the grader reaches its judge at RELAY_BASE, plain http on this container's loopback;
# the relay serves it there, and only the relay holds the judge's key.

RELAY_PORT = 8765
RELAY_BASE = f"http://127.0.0.1:{RELAY_PORT}"
# The most completions the relay serves in one grade (the graders ask for at most 11). Code the grader runs in its
# container can read the relay token from a parent's /proc/<pid>/environ, so this bounds what it can spend.
JUDGE_CALL_LIMIT = 50


class GraderError(Exception):
    """The grader or its environment failed; nothing was measured. `evidence` is what the attempt left."""

    def __init__(self, message: str, **evidence):
        super().__init__(message)
        self.evidence = evidence


def score_from_metrics(m: dict, llm_judge: bool) -> tuple[float | None, str | None]:
    """(score, None) under the task's reward rule, or (None, why) when the grade itself failed."""
    status = str(m.get("exec_status") or "")
    if not status:
        return None, "metrics.json carries no exec_status"
    if status in CANDIDATE_STATUSES:
        return 0.0, None                  # no usable deliverable: the reward rule's 0
    if status != "ok":
        why = m.get("reason") or m.get("note") or m.get("error") or ""
        return None, f"grader reported {status}: {why}".strip()
    try:
        raw = float(m["combined_score"])
    except (KeyError, TypeError, ValueError):
        return None, "metrics.json carries no numeric combined_score"
    if not math.isfinite(raw):
        return None, f"combined_score is {raw}"
    try:
        valid = float(m.get("valid", 0.0))
    except (TypeError, ValueError):
        valid = 0.0
    if valid <= 0.0:
        return 0.0, None
    if llm_judge and "judge_status" in m and not (str(m["judge_status"]) in JUDGE_OK
                                                  or str(m["judge_status"]).startswith(JUDGE_OK_PREFIXES)):
        return None, f"the in-grader judge did not answer: judge_status={m['judge_status']!r}"
    return min(1.0, max(0.0, raw)), None


def retryable(exc: Exception) -> bool:
    """A call that failed for want of capacity: by the exception's type, else its HTTP status, else its text."""
    if any(k in type(exc).__name__ for k in RETRYABLE_TYPES):
        return True
    code = getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code in RETRYABLE_STATUS
    return bool(RETRYABLE_TEXT.search(str(exc)))


TRUNCATED = ("length", "max_tokens")      # the finish_reason of a reply cut off at its output limit
OBJECT_START = re.compile(r'\{\s*"')        # a brace group that starts like a JSON object


def judge_reply(text: str, finish_reason: str | None = None) -> str:
    """The reply the relay hands the grader: `text` as it came, unless the graders' own parse -- json.loads of the
    span from its first "{" to its last "}" -- fails on it, as it does when the judge answers twice ("Correction,
    strict JSON: ..."); then the last complete JSON object at the reply's top level (inside no other braces). Never
    an answer the judge went on to take back: a reply cut off at its output limit (TRUNCATED), or one with a later
    top-level group that starts like an object and does not parse, or that never closes (a correction cut short),
    goes on unchanged, so the grader's parse fails as it always did and its retry asks again. A reply that parse
    accepts, or that holds no complete object, is never changed."""
    try:
        json.loads(text[text.index("{"):text.rindex("}") + 1])
        return text
    except ValueError:                    # no braces, or a span that is not one JSON value
        pass
    if finish_reason in TRUNCATED:
        return text
    last, last_end, doubt, depth, start, quoted, escaped = None, -1, -1, 0, 0, False, False
    for i, c in enumerate(text):
        if quoted:                        # inside a JSON string: braces there do not count
            if escaped:
                escaped = False
            elif c == "\\":
                escaped = True
            elif c == '"':
                quoted = False
        elif c == '"' and depth:          # a quote in the prose around the objects opens no string
            quoted = True
        elif c == "{":
            start = i if depth == 0 else start
            depth += 1
        elif c == "}" and depth:
            depth -= 1
            if depth == 0:
                try:
                    whole = isinstance(json.loads(text[start:i + 1]), dict)
                except ValueError:
                    whole = False
                if whole:
                    last, last_end = text[start:i + 1], i
                elif OBJECT_START.match(text, start):
                    doubt = i             # an object that does not parse: if it comes last, a correction gone wrong
    if depth:                             # a group still open at the end: a correction cut short
        doubt = len(text)
    return text if last is None or doubt > last_end else last


def relayed(body: dict, text: str, spent: dict, rec: dict) -> dict:
    """The chat completion a relay answers the grader with: judge_reply of the judge's `text`, the call's record `rec`
    noting a reply it cut."""
    finish = spent.get("finish_reason")
    content = judge_reply(text, finish)
    if content != text:
        rec["reply_kept"] = f"the last of its JSON objects, {len(content)} of {len(text)} characters"
    return {"object": "chat.completion", "model": body.get("model"),
            "choices": [{"index": 0, "finish_reason": finish or "stop",
                         "message": {"role": "assistant", "content": content}}]}


# block_on_close off: closing the relay never waits for a judge call still in flight, as after the grader was killed
class _UnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads, block_on_close = True, False


class _LoopbackServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads, block_on_close = True, False


class JudgeRelay:
    """OpenAI-compatible POST /v1/chat/completions, answered by complete_fn(messages, max_tokens, temperature) ->
    text, or (text, what the call spent), which each call's record keeps. The grader reaches it as RELAY_BASE (its
    transport accepts plain http on loopback only): on the loopback itself, where the grader runs as another user
    beside it (no `path`; given one, the relay listens on that unix socket instead)."""

    def __init__(self, complete_fn, path: Path | None = None, retry_waits=RETRY_WAITS, budget_sec=RETRY_BUDGET_SEC):
        self.token = secrets.token_urlsafe(24)
        self.calls: list[dict] = []
        self.served = 0
        self._fn, self._waits, self._budget, self._lock = complete_fn, tuple(retry_waits), budget_sec, threading.Lock()
        relay = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _reply(self, code: int, obj: dict) -> None:
                data = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                if self.headers.get("Authorization") != f"Bearer {relay.token}":
                    return self._reply(401, {"error": "bad token"})
                if not self.path.rstrip("/").endswith("/chat/completions"):
                    return self._reply(404, {"error": f"no route {self.path}"})
                with relay._lock:
                    relay.served += 1
                    over = relay.served > JUDGE_CALL_LIMIT
                if over:
                    return self._reply(429, {"error": f"more than {JUDGE_CALL_LIMIT} judge calls in one grade"})
                try:
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                except ValueError:
                    return self._reply(400, {"error": "body is not JSON"})
                rec = {"requested_model": body.get("model"), "ok": False,
                       "chars_in": sum(len(str(m.get("content", ""))) for m in body.get("messages") or [])}
                t0 = time.time()
                try:
                    text, spent = relay.complete(body)
                    rec.update(ok=True, chars_out=len(text), **spent)
                    code, reply = 200, relayed(body, text, spent, rec)
                except Exception as e:  # noqa: BLE001 -- the grader sees an HTTP error and records it
                    rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
                    # 502 only for what asking again may cure (complete() retried it already); a refusal or a request
                    # the judge rejects is a 400, which a grader's client does not send again
                    code, reply = (502 if retryable(e) else 400), {"error": rec["error"]}
                rec["seconds"] = round(time.time() - t0, 1)
                with relay._lock:             # recorded before the grader can read the answer
                    relay.calls.append(rec)
                self._reply(code, reply)

        self.path, self.base = Path(path) if path is not None else None, RELAY_BASE
        if self.path is None:
            self._server = _LoopbackServer(("127.0.0.1", RELAY_PORT), Handler)
        else:
            self._server = _UnixHTTPServer(str(self.path), Handler)
            self.path.chmod(0o666)        # any user may connect, root without CAP_DAC_OVERRIDE included
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def complete(self, body: dict) -> tuple[str, dict]:
        start, waits = time.time(), list(self._waits)
        while True:
            try:
                out = self._fn(body.get("messages") or [], int(body.get("max_tokens") or 4000),
                               float(body.get("temperature") or 0.0))
                return out if isinstance(out, tuple) else (out, {})
            except Exception as e:  # noqa: BLE001
                if not waits or not retryable(e) or time.time() - start + waits[0] > self._budget:
                    raise
                time.sleep(waits.pop(0))

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


def write_failure(out: Path, result: dict, error: str, **evidence) -> None:
    """A grade that measured nothing leaves its evidence in <out stem>.failed.json -- never in --out, which only
    a measured grade writes."""
    path = out.with_name(out.stem + ".failed.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dict(result, grader_failed=error, **evidence), indent=2, ensure_ascii=False,
                               default=str) + "\n", encoding="utf-8")


# The task's grader, as tests/Dockerfile installs it, runs as GRADER_USER: it cannot read the key in this root
# process's environment, and the relay (JudgeRelay, on this container's loopback) answers its
# judge calls.
GRADER_DIR = "/grader"
GRADER_USER = "grader"


def grade_here(submission: Path, model: str, workdir: Path):
    """(metrics, artifacts, judge calls, grader log) of one grade; GraderError when nothing was measured. The grader
    runs as GRADER_USER with a clean environment that carries the relay's address and token, never the judge's key,
    which this root process's environment holds and another user cannot read."""
    cand, results = workdir / "candidate", workdir / "results"
    cand.mkdir()
    results.mkdir()
    shutil.copyfile(submission, cand / SUBMISSION)
    for d in (workdir, cand):
        d.chmod(0o755)
    (cand / SUBMISSION).chmod(0o644)
    shutil.chown(results, GRADER_USER, GRADER_USER)
    relay = JudgeRelay(openai_complete(model)) if LLM_JUDGE else None
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(results), "PYTHONDONTWRITEBYTECODE": "1",
           "LITELLM_PROXY_API_BASE": relay.base if relay else "", "LITELLM_PROXY_API_KEY": relay.token if relay else "",
           "REWARDKIT_JUDGE": model, "JUDGE_CLIENT_REPO": RUNTIME, "JUDGE_CLIENT_REPO_ROOT": RUNTIME,
           "FRONTIER_ENGINEERING_ROOT": RUNTIME}
    argv = ["runuser", "-u", GRADER_USER, "--", "env", "-i", *(f"{k}={v}" for k, v in env.items()),
            "python", "verification/run_grade.py", str(cand / SUBMISSION),
            "--metrics-out", str(results / "metrics.json"), "--artifacts-out", str(results / "artifacts.json")]
    try:
        p = subprocess.Popen(argv, cwd=GRADER_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             start_new_session=True)
        try:
            out, err = p.communicate(timeout=GRADER_TIMEOUT_SEC)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, 9)
            p.communicate()
            raise GraderError(f"the grader ran past {GRADER_TIMEOUT_SEC} s", judge_call_log=relay.calls if relay else [])
        log = (out[-3000:] + "\n" + err[-3000:]).strip()
    finally:
        if relay:
            relay.close()
    calls = relay.calls if relay else []
    mp, ap = results / "metrics.json", results / "artifacts.json"
    for f in (mp, ap):
        if f.is_symlink() or (f.exists() and not f.is_file()):
            raise GraderError(f"the grader left {f.name} as a symlink or a non-file", judge_call_log=calls,
                              container_log=log)
    if not mp.is_file():
        raise GraderError(f"the grader left no metrics.json (exit {p.returncode}): {log[-600:]}",
                          judge_call_log=calls, container_log=log)
    if p.returncode != 0:
        raise GraderError(f"the grader exited {p.returncode}; its metrics.json is not trusted: {log[-600:]}",
                          judge_call_log=calls, container_log=log)
    try:
        metrics = json.loads(mp.read_text(encoding="utf-8"))
        artifacts = json.loads(ap.read_text(encoding="utf-8")) if ap.is_file() else {}
    except ValueError as e:
        raise GraderError(f"the grader's output is not JSON: {e}", judge_call_log=calls, container_log=log)
    return metrics, artifacts, calls, log


# The judge's transport in the verifier container, one for every grader: a chat completion from any OpenAI-compatible
# endpoint, JUDGE_BASE_URL with JUDGE_API_KEY. Each fallback is decided on what THIS request sent, so the calls a
# grader makes at once each read the refusal of their own request: the output limit goes as max_completion_tokens, or
# as max_tokens once the endpoint refuses that name; a size it refuses (SIZE_REFUSED) is halved, down to
# MIN_OUTPUT_TOKENS, for this call and every later one (never grown back), unless the prompt alone is too long
# (input_overflow), which no smaller limit fixes; temperature is left out once the endpoint refuses it (some models
# take only their default). A reply cut off while it is read (a reset, an IncompleteRead, a TLS record cut short), an
# error's as well as an answer's, is the connection's failure, which the caller's retryable() sends again. No body
# reaches an exception or a log with the judge's key in it, should the endpoint echo it (_redacted).
MIN_OUTPUT_TOKENS = 1024                    # the judge answers with a JSON object
# A 400 that refuses the output limit's size, not its name: more than the model writes in one reply, or more than its
# context window leaves after the prompt (as OpenAI, vLLM, Anthropic, Gemini and the gateways in front of them say it)
SIZE_REFUSED = re.compile(r"too large|exceed|maximum context length|context[_ ](?:length|window)|supported range"
                          r"|at most \d|must be (?:<=|less than|at most)|\d\s*>\s*\d", re.IGNORECASE)
# A 400 that says the prompt alone fills the context window (Anthropic, Gemini, OpenAI); vLLM's "you requested N
# tokens (P in the messages, C in the completion)" is weighed in input_overflow
INPUT_REFUSED = re.compile(r"prompt is too long|input token count|input is too long|too many input tokens"
                           r"|messages resulted in", re.IGNORECASE)
REFUSED = ("content_filter", "refusal")     # the finish_reason of a request the judge declined
# What later requests send, as refusals taught it: the limit's name, a cap on its size, whether temperature goes
SENT_AS = {"limit": "max_completion_tokens", "cap": None, "temperature": True}
SENT_AS_LOCK = threading.Lock()


class APIConnectionError(RuntimeError):
    """The endpoint could not be reached, did not answer in time, or cut its reply off (retryable() retries it by
    name)."""


class APIStatusError(RuntimeError):
    def __init__(self, status_code: int, body: str):
        super().__init__(f"HTTP {status_code}: {body[:300]}")
        self.status_code, self.body = status_code, body


class NoCompletion(RuntimeError):
    """A 200 whose body is not a chat completion with a message, as some gateways answer an upstream failure: sent
    again, like the bad gateway's 502 it stands for."""
    status_code = 502           # what retryable() reads


class JudgeRefused(RuntimeError):
    """The judge declined the request: no text, finish_reason "content_filter" or "refusal" (an Anthropic model's
    stop_reason refusal through an OpenAI-compatible gateway). A refusal carries no grade, and asking again would get
    the same; never sent again (retryable() reads status_code)."""
    status_code = 400


def _redacted(text: str) -> str:
    """`text` without the judge's key, should the endpoint echo it (a 401 that quotes the key it refused)."""
    key = os.environ.get("JUDGE_API_KEY") or ""
    return text.replace(key, "[the key]") if key else text


def _said(data: bytes) -> str:
    """What a reply that is no chat completion said, for the log: its error's message when it has one, else its start;
    never the judge's key."""
    text = data.decode("utf-8", errors="replace")
    try:
        error = json.loads(text).get("error")
        text = str(error.get("message") or error) if isinstance(error, dict) else str(error or text)
    except (ValueError, AttributeError):
        pass
    return _redacted(text)[:300]


def input_overflow(said: str) -> bool:
    """Whether a 400 refuses the prompt itself (more than the context window holds), not the output limit's size."""
    window = re.search(r"maximum context length is (\d+)", said)
    prompt = re.search(r"(\d+) (?:tokens )?in the messages", said)
    if window and prompt:
        return int(prompt.group(1)) >= int(window.group(1))
    return bool(INPUT_REFUSED.search(said))


def chat_completion(base: str, model: str, messages: list, max_tokens: int, temperature: float | None = None,
                    timeout: float = 1800) -> tuple[str, dict]:
    """(text, what the call sent and spent) of one chat completion at `base`, the output limit at most `max_tokens`,
    with `temperature` unless it is None or the endpoint refused it. APIStatusError, APIConnectionError, NoCompletion
    or JudgeRefused when it gives none."""
    while True:
        with SENT_AS_LOCK:
            limit, cap, with_temperature = SENT_AS["limit"], SENT_AS["cap"], SENT_AS["temperature"]
        tokens = max_tokens if cap is None else min(max_tokens, cap)
        body = {"model": model, "messages": messages, limit: tokens}
        if temperature is not None and with_temperature:
            body["temperature"] = temperature
        req = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {os.environ.get('JUDGE_API_KEY', '')}"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
        except urllib.error.HTTPError as exc:
            try:
                said = _redacted(exc.read().decode("utf-8", errors="replace"))
            except (OSError, http.client.HTTPException) as cut:
                raise APIConnectionError(f"HTTP {exc.code} cut off: {type(cut).__name__}: {cut}") from None
            if exc.code == 400 and SIZE_REFUSED.search(said) and not input_overflow(said):
                if tokens > MIN_OUTPUT_TOKENS:
                    with SENT_AS_LOCK:
                        SENT_AS["cap"] = min(SENT_AS["cap"] or tokens, max(MIN_OUTPUT_TOKENS, tokens // 2))
                    print(f"the judge refused {tokens} output tokens ({said[:200]}); asking for fewer", file=sys.stderr)
                    continue
            elif exc.code == 400 and limit == "max_completion_tokens" and limit in said:
                with SENT_AS_LOCK:
                    SENT_AS["limit"] = "max_tokens"
                continue
            elif exc.code == 400 and "temperature" in body and "temperature" in said:
                with SENT_AS_LOCK:
                    SENT_AS["temperature"] = False
                continue
            raise APIStatusError(exc.code, said) from None
        except (OSError, http.client.HTTPException) as exc:
            # URLError, a timeout, a reset, a TLS record cut short (ssl.SSLError) are OSErrors, and a reply cut off
            # mid-body (IncompleteRead) an HTTPException: the connection's failure
            raise APIConnectionError(_redacted(f"{type(exc).__name__}: {exc}")) from None
        try:
            reply = json.loads(data)
            choice = reply["choices"][0]
            text = choice["message"].get("content") or ""
        except (ValueError, LookupError, TypeError, AttributeError):
            raise NoCompletion(f"HTTP 200 without a chat completion: {_said(data)}") from None
        if not text.strip() and choice.get("finish_reason") in REFUSED:
            raise JudgeRefused(f"the judge declined the request (finish_reason {choice['finish_reason']!r})")
        usage = reply.get("usage") if isinstance(reply.get("usage"), dict) else {}
        return text, {"max_tokens_sent": tokens, "finish_reason": choice.get("finish_reason"),
                      "completion_tokens": usage.get("completion_tokens")}


DEFAULT_JUDGE_MODEL = "claude-opus-5-5"
CALL_TIMEOUT_SEC = 270                    # inside the grader's own call timeout


def openai_complete(model: str):
    """complete(messages, max_tokens, temperature) for JudgeRelay, through the verifier's transport (chat_completion):
    the grader's max_tokens plus JUDGE_THINKING_ALLOWANCE as the output limit, the grader's temperature."""
    base = os.environ.get("JUDGE_BASE_URL", "").rstrip("/")
    if not base:
        raise GraderError("JUDGE_BASE_URL is not set: the judge's OpenAI-compatible endpoint, e.g. "
                          "http://localhost:4000/v1")

    def complete(messages, max_tokens, temperature):
        text, spent = chat_completion(base, model, messages, max_tokens + JUDGE_THINKING_ALLOWANCE, temperature,
                                      timeout=CALL_TIMEOUT_SEC)
        return text, {"max_tokens_requested": max_tokens, **spent}
    return complete


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--submission", required=True, type=Path,
                    help=f"the collected deliverable: the directory holding {SUBMISSION}, or the file")
    ap.add_argument("--out", type=Path, default=Path("grade.json"))
    ap.add_argument("--model", default=os.environ.get("JUDGE_MODEL") or DEFAULT_JUDGE_MODEL)
    a = ap.parse_args()
    if not a.submission.exists():
        sys.exit(f"submission does not exist: {a.submission}")
    sub = a.submission if a.submission.is_file() else a.submission / SUBMISSION
    result = {"task_id": TASK, "judge_model": a.model, "score_key": "combined_score"}
    if not sub.is_file() or sub.is_symlink():
        result.update(reward=0.0, exec_status="ERR_NO_SUBMISSION",
                      note=f"{SUBMISSION} is a symlink" if sub.is_symlink() else f"no {SUBMISSION} was collected")
    else:
        with tempfile.TemporaryDirectory(prefix="grader_") as work:
            try:
                metrics, artifacts, calls, log = grade_here(sub, a.model, Path(work))
            except GraderError as e:
                write_failure(a.out, result, str(e), **e.evidence)
                sys.exit(f"GRADER FAILED: {e}")
        score, error = score_from_metrics(metrics, LLM_JUDGE)
        if error:
            write_failure(a.out, result, error, metrics=metrics, artifacts=artifacts, judge_call_log=calls,
                          container_log=log)
            sys.exit(f"GRADER FAILED: {error}")
        result.update(reward=score, exec_status=metrics.get("exec_status"), valid=metrics.get("valid"),
                      judge_status=metrics.get("judge_status"), judge_calls=len(calls), judge_call_log=calls,
                      metrics=metrics, artifacts=artifacts, container_log=log)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in ("metrics", "artifacts", "judge_call_log",
                                                                  "container_log")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
