"""Retries with exponential backoff and jitter, for model calls (tool calls use the same backoff).

Only transient failures are retried: timeouts, dropped connections, rate limits (429), 408/409 and
5xx. A bad request or bad key fails at once. Every retry is reported through `on_retry`, so the
trace shows it.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from typing import TypeVar

import openai

T = TypeVar("T")
RETRY_STATUS = {408, 409, 429}


def backoff_s(attempt: int, base_s: float, cap_s: float) -> float:
    """Wait before retry number attempt+1: base x 2^attempt, capped, with jitter (50-100 %)."""
    return min(cap_s, base_s * 2 ** attempt) * random.uniform(0.5, 1.0)


def is_retryable(e: BaseException) -> bool:
    if isinstance(e, openai.APIConnectionError):  # includes APITimeoutError
        return True
    if isinstance(e, openai.APIStatusError):
        return e.status_code in RETRY_STATUS or e.status_code >= 500
    return False


def _retry_after_s(e: BaseException) -> float | None:
    response = getattr(e, "response", None)
    value = response.headers.get("retry-after") if response is not None else None
    try:
        return min(60.0, float(value)) if value else None
    except ValueError:
        return None


def call_with_retries(call: Callable[[], T], *, retries: int, base_s: float, cap_s: float = 30.0,
                      on_retry: Callable[[int, str, float], None] | None = None,
                      sleep: Callable[[float], None] = time.sleep) -> T:
    """Run call(); on a transient model-endpoint error wait and try again, up to `retries` times."""
    for attempt in range(retries + 1):
        try:
            return call()
        except openai.APIError as e:
            if attempt == retries or not is_retryable(e):
                raise
            wait = _retry_after_s(e) or backoff_s(attempt, base_s, cap_s)
            if on_retry:
                on_retry(attempt + 1, f"{type(e).__name__}: {str(e)[:160]}", wait)
            sleep(wait)
    raise AssertionError("unreachable")
