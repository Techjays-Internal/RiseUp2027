"""Bounded retries for provider HTTP GET requests (MFapi.in, Alpha Vantage).

One policy for every data provider:
- retry only transient failures: timeouts, connection errors, HTTP 429 and HTTP 500/502/503/504;
- never retry other 4xx responses or request-building errors (the same request would fail again);
- exponential backoff (base * 2^(n-1), capped), with optional jitter (50-100 % of the delay);
- honour a Retry-After header (seconds or HTTP date) instead of the backoff, unless it is longer
  than `retry_after_cap`, in which case we give up straight away;
- stop when the next attempt could not finish within `budget_seconds`, so the total time of one
  provider request stays bounded: at most budget_seconds plus one timeout in the worst case.

Every attempt is described by a small dict (no URL, no parameters, so no API key) and is
- logged at INFO level, and
- appended to the active `collect_attempts()` list, which the ToolRegistry uses to put the
  attempts into the trace without changing any tool's return value.

Week 2 Day 3: an optional run deadline (`deadline_scope`, a monotonic timestamp set by the
agent for the current run) is also respected: each attempt's timeout is shortened to the time
left, and no attempt or backoff sleep starts once the deadline is too close. The error type is
then `run_deadline_exceeded`. Outside a deadline scope (raw loop, direct tool use) nothing changes.

The LLM is NOT retried here: the OpenAI SDK has its own retry loop (`LLM_MAX_RETRIES`, kept at 0
for subAPI), and adding a second one would multiply attempts.
"""

import logging
import random
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

from services.structured_logging import log_event

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})

_attempt_log: ContextVar[list | None] = ContextVar("provider_attempts", default=None)
_run_deadline: ContextVar[float | None] = ContextVar("run_deadline", default=None)

# Do not start an HTTP attempt with less time than this left before the run deadline.
MIN_ATTEMPT_SECONDS = 0.5


@dataclass(frozen=True)
class RetryPolicy:
    max_retries: int = 1          # retries after the first attempt (0 disables retries)
    base_delay: float = 1.0       # first backoff delay in seconds
    max_delay: float = 8.0        # cap for any single backoff delay
    jitter: bool = True
    retry_after_cap: float = 10.0
    budget_seconds: float = 30.0

    def backoff(self, retry_number: int, rand=random.random) -> float:
        """Delay before retry `retry_number` (1-based): exponential, capped, optionally jittered."""
        delay = min(self.max_delay, self.base_delay * 2 ** (retry_number - 1))
        return delay * (0.5 + 0.5 * rand()) if self.jitter else delay


@dataclass
class HttpOutcome:
    response: requests.Response | None   # the final response, if any was received
    error_type: str | None               # timeout | connection_error | http_error (no response)
    attempts: list[dict] = field(default_factory=list)


def parse_retry_after(value, now: datetime | None = None) -> float | None:
    """Seconds to wait from a Retry-After header value (delta-seconds or HTTP date), else None."""
    if not isinstance(value, str) or not value.strip():
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - (now or datetime.now(timezone.utc))).total_seconds())


@contextmanager
def collect_attempts():
    """Collect the attempt records of every provider request made inside the block."""
    attempts: list[dict] = []
    token = _attempt_log.set(attempts)
    try:
        yield attempts
    finally:
        _attempt_log.reset(token)


@contextmanager
def deadline_scope(deadline: float | None):
    """Make provider requests inside the block respect a run deadline (time.monotonic() value)."""
    token = _run_deadline.set(deadline)
    try:
        yield
    finally:
        _run_deadline.reset(token)


def _publish(record: dict) -> None:
    collected = _attempt_log.get()
    if collected is not None:
        collected.append(record)


def get_with_retries(url: str, *, params: dict | None, timeout: float, policy: RetryPolicy, provider: str,
                     sleep=time.sleep, clock=time.monotonic, rand=random.random) -> HttpOutcome:
    """GET with the retry policy above. Never raises for network errors."""
    attempts: list[dict] = []
    started = clock()
    max_attempts = 1 + max(0, policy.max_retries)
    response, error_type = None, None

    deadline = _run_deadline.get()
    for number in range(1, max_attempts + 1):
        attempt_start = clock()
        attempt_timeout = timeout
        if deadline is not None:
            left = deadline - attempt_start
            if left < MIN_ATTEMPT_SECONDS:
                record = {"provider": provider, "attempt": number, "max_attempts": max_attempts,
                          "outcome": "not_started_deadline", "status_code": None, "latency_ms": 0.0,
                          "decision": "give_up_deadline"}
                attempts.append(record)
                _publish(record)
                log_event(logger, "provider_attempt", message=f"{provider} attempt {number}/{max_attempts} not "
                          "started: run deadline reached", component="provider", operation="http_get",
                          provider=provider, retry_attempt=number, status="not_started", decision="give_up_deadline")
                if response is None and error_type is None:
                    error_type = "run_deadline_exceeded"
                break
            attempt_timeout = min(timeout, left)
        response, error_type = None, None
        try:
            response = requests.get(url, params=params, timeout=attempt_timeout)
        except requests.Timeout:  # checked first: ConnectTimeout is also a ConnectionError
            error_type = "timeout"
        except requests.ConnectionError:
            error_type = "connection_error"
        except requests.RequestException:
            error_type = "http_error"

        status = response.status_code if response is not None else None
        record = {
            "provider": provider,
            "attempt": number,
            "max_attempts": max_attempts,
            "outcome": error_type or f"http_{status}",
            "status_code": status,
            "latency_ms": round((clock() - attempt_start) * 1000, 1),
        }
        transient = error_type in ("timeout", "connection_error") or status in RETRYABLE_STATUS
        if not transient:
            record["decision"] = "done"
        elif number == max_attempts:
            record["decision"] = "give_up_retries_exhausted" if max_attempts > 1 else "give_up_no_retries"
        else:
            delay = policy.backoff(number, rand)
            retry_after = parse_retry_after(response.headers.get("Retry-After")) if response is not None else None
            if retry_after is not None:
                record["retry_after_s"] = retry_after
                delay = retry_after
            elapsed = clock() - started
            if retry_after is not None and retry_after > policy.retry_after_cap:
                record["decision"] = "give_up_retry_after_too_long"
            elif elapsed + delay + timeout > policy.budget_seconds:
                record["decision"] = "give_up_budget"
            elif deadline is not None and clock() + delay + MIN_ATTEMPT_SECONDS > deadline:
                record["decision"] = "give_up_deadline"
            else:
                record["decision"] = "retry"
                record["sleep_s"] = round(delay, 3)

        attempts.append(record)
        _publish(record)
        if record["decision"] != "done":
            sleep_text = f" in {record['sleep_s']:.2f}s" if "sleep_s" in record else ""
            log_event(logger, "provider_attempt",
                      message=f"{provider} attempt {number}/{max_attempts}: {record['outcome']} "
                              f"({record['latency_ms']:.0f} ms) -> {record['decision']}{sleep_text}",
                      component="provider", operation="http_get", provider=provider, retry_attempt=number,
                      status=record["outcome"], duration_ms=record["latency_ms"], decision=record["decision"],
                      **({"sleep_s": record["sleep_s"]} if "sleep_s" in record else {}))
        if record["decision"] != "retry":
            break
        sleep(record["sleep_s"])

    return HttpOutcome(response=response if error_type is None else None, error_type=error_type, attempts=attempts)


def provider_policy(settings, max_retries: int, base_delay: float) -> RetryPolicy:
    """Build a provider's policy from the shared settings (config.py)."""
    return RetryPolicy(
        max_retries=max_retries,
        base_delay=base_delay,
        max_delay=settings.retry_max_backoff_seconds,
        jitter=settings.retry_jitter,
        retry_after_cap=settings.retry_after_max_seconds,
        budget_seconds=settings.retry_budget_seconds,
    )
