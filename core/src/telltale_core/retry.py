"""Retry with exponential backoff, jitter and a cap, for Telltale's own external calls (H03).

Used by the LLM adapter (``telltale_core.llm``) and by downloads. Only errors the caller
classifies as retryable are retried (timeouts, 429/5xx, connection errors, a transient
subprocess kill); schema, validation and auth errors are never retried.

Defaults come from ``harness.retry_*`` in config (DECISIONS.md "H03 briefing answers" Q4):
3 retries, delays 1 s → 2 s → 4 s (capped at 8 s) plus up to 25 % jitter, at most 30 s of
waiting in total. Every retry is logged (``structlog``) and reported to an ``on_retry``
callback so the caller can trace it.
"""

from __future__ import annotations

import contextlib
import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import structlog

log = structlog.get_logger("telltale.retry")
_stdlog = logging.getLogger("telltale.retry")


@dataclass(frozen=True)
class RetryPolicy:
    """``retries`` extra attempts after the first; delay ``base_s * 2**n`` capped at ``max_s``,
    plus jitter (0–25 % of the delay); stop when the summed waits would pass ``total_s``."""

    retries: int = 3
    base_s: float = 1.0
    max_s: float = 8.0
    total_s: float = 30.0
    jitter: bool = True

    @classmethod
    def none(cls) -> RetryPolicy:
        return cls(retries=0)

    @classmethod
    def from_settings(cls, settings: Any) -> RetryPolicy:
        """From a ``Settings`` object (``harness`` section); defaults when it is missing."""
        h = getattr(settings, "harness", None)
        if h is None:
            return cls()
        return cls(
            retries=h.retry_attempts,
            base_s=h.retry_base_s,
            max_s=h.retry_max_s,
            total_s=h.retry_total_s,
            jitter=h.retry_jitter,
        )

    def delay(self, n: int, rng: random.Random | None = None) -> float:
        """Wait before retry ``n`` (0-based)."""
        d = min(self.max_s, self.base_s * (2**n))
        if self.jitter:
            d += (rng or random).uniform(0, d * 0.25)
        return min(d, self.max_s * 1.25)


@dataclass
class RetryRecord:
    attempt: int  # the attempt that failed (1-based)
    error: str
    delay_s: float


@dataclass
class RetryState:
    records: list[RetryRecord] = field(default_factory=list)

    @property
    def waited_s(self) -> float:
        return sum(r.delay_s for r in self.records)


def retry_call[T](
    fn: Callable[[], T],
    policy: RetryPolicy,
    is_retryable: Callable[[BaseException], bool],
    *,
    what: str = "call",
    on_retry: Callable[[RetryRecord], None] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    state: RetryState | None = None,
) -> T:
    """Run ``fn``; on a retryable exception wait and try again, within the policy's caps.
    The last exception is re-raised (with ``retries`` set to the records when possible)."""
    st = state if state is not None else RetryState()
    attempt = 0
    while True:
        attempt += 1
        try:
            return fn()
        except Exception as exc:
            n = attempt - 1
            if not is_retryable(exc) or n >= policy.retries:
                _attach(exc, st)
                raise
            delay = policy.delay(n)
            if st.waited_s + delay > policy.total_s:
                log.warning("retry.give_up", what=what, attempt=attempt, reason="total wait cap")
                _attach(exc, st)
                raise
            rec = RetryRecord(attempt=attempt, error=_short(exc), delay_s=round(delay, 3))
            st.records.append(rec)
            # Each retry is recorded in ``RetryState`` and traced (``on_retry``). The per-attempt
            # line goes to stdlib logging at debug (silent unless configured): a structlog line
            # would leak into CLI output on the sensor path. Giving up stays a structlog warning.
            _stdlog.debug(
                "retry what=%s attempt=%d delay_s=%s error=%s",
                what,
                attempt,
                rec.delay_s,
                rec.error,
            )
            if on_retry is not None:
                with contextlib.suppress(Exception):  # tracing must never break the call
                    on_retry(rec)
            sleep(delay)


def fast_policy(retries: int, settings: Any = None) -> RetryPolicy:
    """Short backoff for latency-sensitive calls (the decision service):
    ``harness.fast_retry_base_s`` → ``harness.fast_retry_max_s``, ``retries`` retries."""
    h = getattr(settings, "harness", None)
    if h is None:
        try:
            from telltale_core.config import load_config  # noqa: PLC0415

            h = load_config().harness
        except Exception:  # bad config must not break the caller: use the defaults
            from telltale_core.config import HarnessConfig  # noqa: PLC0415

            h = HarnessConfig()
    return RetryPolicy(
        retries=retries,
        base_s=h.fast_retry_base_s,
        max_s=h.fast_retry_max_s,
        total_s=max(h.fast_retry_max_s * 1.25 * max(retries, 1), 0.0),
        jitter=h.retry_jitter,
    )


RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504, 529})
_NETWORK_NAMES = (
    "Timeout",
    "ConnectError",
    "ConnectionError",
    "RemoteProtocolError",
    "ReadError",
    "WriteError",
    "NetworkError",
    "URLError",
    "IncompleteRead",
    "ConnectionResetError",
    "ConnectionRefusedError",
    "TimeoutError",
)


def is_retryable_network(exc: BaseException) -> bool:
    """Timeouts, connection errors and 408/429/5xx responses (httpx, urllib, requests,
    huggingface_hub). Client errors (4xx), bad JSON and validation errors are not."""
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    response = getattr(exc, "response", None)
    if status is None and response is not None:
        status = getattr(response, "status_code", None)
    if isinstance(status, int):
        return status in RETRYABLE_STATUS
    names = {c.__name__ for c in type(exc).__mro__}
    return any(n.endswith(_NETWORK_NAMES) or n in _NETWORK_NAMES for n in names)


def _short(exc: BaseException) -> str:
    return f"{exc.__class__.__name__}: {str(exc)[:200]}"


def _attach(exc: BaseException, st: RetryState) -> None:
    with contextlib.suppress(Exception):
        exc.retries = list(st.records)  # type: ignore[attr-defined]


__all__ = [
    "RetryPolicy",
    "RetryRecord",
    "RetryState",
    "fast_policy",
    "is_retryable_network",
    "retry_call",
]
