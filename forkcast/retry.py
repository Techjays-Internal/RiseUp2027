"""Retries with exponential backoff and jitter for an outside HTTP call, inside a time budget.

    response = await send_with_retries(lambda: http.post(url, json=body), FDC_RETRY)

An attempt is retried when it times out or fails to connect, or when the server answers with a
status that means "try again" (408, 429, 5xx). Anything else, a success or a 4xx, is returned at
once. A Retry-After header is honoured when it fits the budget, and when it doesn't the last
response is returned rather than waiting.

The budget is the promise: an attempt starts only if it could finish (attempt_timeout_s) before
budget_s has passed since the first one, so a slow service costs at most the budget plus nothing.
Sleep, the clock and jitter are injectable so tests never wait.
"""

import asyncio
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

RETRY_STATUSES = frozenset({408, 429, 500, 502, 503, 504})


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int  # in all, the first included
    base_delay: float  # seconds before the second attempt; doubles each time
    max_delay: float  # cap on one wait
    budget_s: float  # no attempt starts that could end after this
    attempt_timeout_s: float  # how long one attempt can take (the HTTP client's timeout)


def _retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None  # an HTTP date: treat it like no hint


async def send_with_retries(
    send: Callable[[], Awaitable[httpx.Response]],
    policy: RetryPolicy,
    *,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    now: Callable[[], float] = time.monotonic,
    jitter: Callable[[], float] = random.random,
) -> httpx.Response:
    """The first response that should not be retried, or the last one; raises the last
    httpx.TransportError when every attempt failed to get any response."""
    start = now()
    error: httpx.TransportError | None = None
    response: httpx.Response | None = None
    for attempt in range(1, policy.attempts + 1):
        error, response = None, None
        try:
            response = await send()
        except httpx.TransportError as e:
            error = e
        if response is not None and response.status_code not in RETRY_STATUSES:
            return response
        if attempt == policy.attempts:
            break
        delay = min(policy.max_delay, policy.base_delay * 2 ** (attempt - 1)) * (0.5 + jitter() / 2)
        hint = _retry_after(response) if response is not None else None
        if hint is not None:
            delay = hint
        if now() - start + delay + policy.attempt_timeout_s > policy.budget_s:
            break
        await sleep(delay)
    if response is not None:
        return response
    assert error is not None
    raise error
