"""The in-grader judge's credentials: the loopback relay tests/verify.py serves."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class CredentialPool:
    base: str
    key: str

    @classmethod
    def judge_pool_from_env(cls) -> "CredentialPool":
        base = os.environ.get("LITELLM_PROXY_API_BASE", "").strip()
        key = os.environ.get("LITELLM_PROXY_API_KEY", "").strip()
        if not base or not key:
            raise RuntimeError("no judge relay: LITELLM_PROXY_API_BASE / LITELLM_PROXY_API_KEY are unset")
        return cls(base=base, key=key)
