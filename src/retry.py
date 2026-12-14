"""Explicit retry with exponential backoff for gateway calls.

Until Week 3 the agent relied on the OpenAI client's built-in retries (max_retries=3), so the backoff
schedule was a library default that no test covered. This transport makes it ours and testable:

- retries on 429, 500, 502, 503, 504 and on connection errors / timeouts
- delay = min(BASE * 2**attempt, MAX) with +-JITTER, or the server's Retry-After if it sends one
- at most RETRIES retries, then the last response (or error) goes back to the caller, which turns it
  into a clean `gateway_error` outcome

The OpenAI client is then built with max_retries=0 so retries are not doubled.
"""

from __future__ import annotations

import asyncio
import random

import httpx

RETRIES = 3
BASE_DELAY_S = 0.5
MAX_DELAY_S = 8.0
JITTER = 0.1  # +-10%
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


def backoff_delay(attempt: int, retry_after: str | None = None, rng: random.Random | None = None) -> float:
    """Seconds to wait before retry number `attempt` (0-based)."""
    if retry_after:
        try:
            return min(float(retry_after), MAX_DELAY_S)
        except ValueError:
            pass  # HTTP-date form: fall back to our own schedule
    delay = min(BASE_DELAY_S * 2 ** attempt, MAX_DELAY_S)
    return delay * (1 + (rng or random).uniform(-JITTER, JITTER))


class RetryTransport(httpx.AsyncBaseTransport):
    def __init__(self, inner: httpx.AsyncBaseTransport | None = None, retries: int = RETRIES,
                 sleep=asyncio.sleep, rng: random.Random | None = None):
        self.inner = inner or httpx.AsyncHTTPTransport()
        self.retries = retries
        self.sleep = sleep
        self.rng = rng
        self.attempts = 0  # total attempts made, for tests and traces

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        for attempt in range(self.retries + 1):
            self.attempts += 1
            last = attempt == self.retries
            try:
                response = await self.inner.handle_async_request(request)
            except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout, httpx.RemoteProtocolError):
                if last:
                    raise
                await self.sleep(backoff_delay(attempt, rng=self.rng))
                continue
            if response.status_code not in RETRY_STATUSES or last:
                return response
            await response.aclose()
            await self.sleep(backoff_delay(attempt, response.headers.get("retry-after"), rng=self.rng))
        raise AssertionError("unreachable")  # pragma: no cover

    async def aclose(self) -> None:
        await self.inner.aclose()
