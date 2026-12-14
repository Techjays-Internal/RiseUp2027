"""Retries with backoff for model calls: only transient outages (connection
errors, timeouts, 429, 5xx, per ``model_errors.is_outage``) are retried; a genuine
error (400, bad auth, malformed reply) fails at once. Every retry is traced, so a
run that recovered from an outage still shows it."""
import random
import time
from collections.abc import Callable
from typing import Any, TypeVar

from standup_copilot.data.agents.model_errors import is_outage
from standup_copilot.domain.repositories.tracer import Tracer

T = TypeVar("T")

BACKOFF_SECONDS = (2.0, 6.0)  # two retries: ~2 s, then ~6 s (plus up to 25% jitter)


def with_backoff(call: Callable[[], T], tracer: Tracer, trace_input: Any = None,
                 delays: tuple[float, ...] | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 jitter: Callable[[], float] = random.random) -> T:
    """Run ``call``; on an outage wait and try again, up to ``len(delays)`` times.
    The last exception (or any non-outage one) is re-raised for the caller.
    ``delays`` None: the module's ``BACKOFF_SECONDS``, read at call time."""
    delays = BACKOFF_SECONDS if delays is None else delays
    for attempt, delay in enumerate((*delays, None), start=1):
        try:
            return call()
        except Exception as e:
            if delay is None or not is_outage(e):
                raise
            wait = delay * (1 + 0.25 * jitter())
            tracer.log("error", "model", trace_input, None,
                       error=f"retry {attempt}/{len(delays)} in {wait:.1f}s after "
                             f"{type(e).__name__}: {e}")
            sleep(wait)
    raise AssertionError("unreachable")
