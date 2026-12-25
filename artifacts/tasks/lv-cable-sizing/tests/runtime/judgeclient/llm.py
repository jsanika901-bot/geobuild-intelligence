"""generate_response for the in-grader judge: one OpenAI-style chat call to the relay."""
from __future__ import annotations

import asyncio
import json
import os
import urllib.request
from types import SimpleNamespace


def _call(pool, logical_model: str, messages: list, timeout: float, extra: dict) -> SimpleNamespace:
    body = json.dumps({"model": os.environ.get("REWARDKIT_JUDGE") or logical_model, "messages": messages,
                       "max_tokens": int(extra.get("max_tokens", 3000)),
                       "temperature": float(extra.get("temperature", 0))}).encode("utf-8")
    req = urllib.request.Request(pool.base.rstrip("/") + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Authorization": f"Bearer {pool.key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=max(1.0, min(float(timeout), 300.0))) as r:
        content = json.loads(r.read())["choices"][0]["message"]["content"]
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


async def generate_response(*, pool, logical_model: str, messages: list, tools, llm_response_timeout: float,
                            extra_args: dict | None = None):
    if tools:
        raise RuntimeError("the judge relay serves no tools")
    return await asyncio.to_thread(_call, pool, logical_model, messages, llm_response_timeout, extra_args or {})
