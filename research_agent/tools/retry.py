"""Retries with exponential backoff - used by every tool that calls the outside world.

Why: networks fail in short bursts (a timeout, a 503, a rate limit). Trying again after
a short and growing wait (1s, 2s, 4s ... plus a little randomness, "jitter", so many
clients don't retry in lockstep) fixes most of these without bothering the model.

Only TRANSIENT errors are retried. A 404 or a bad URL will fail the same way every time,
so retrying it just wastes time - the caller decides which errors are worth retrying.
"""

import random
import time
from collections.abc import Callable


class RetryError(Exception):
    """All attempts failed. `.last` is the final exception, `.attempts` how many we made."""

    def __init__(self, last: Exception, attempts: int):
        super().__init__(f"gave up after {attempts} attempts: {type(last).__name__}: {last}")
        self.last = last
        self.attempts = attempts


def with_retries[T](
    fn: Callable[[], T],
    *,
    is_retryable: Callable[[Exception], bool],
    attempts: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 8.0,
) -> T:
    """Call fn(); on a retryable error wait and try again, up to `attempts` times in total.

    A non-retryable error is raised immediately. If every attempt fails, RetryError is raised.
    """
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as e:
            if not is_retryable(e):
                raise
            if attempt == attempts:
                raise RetryError(e, attempts) from e
            delay = min(max_delay, base_delay * 2 ** (attempt - 1))
            time.sleep(delay + random.uniform(0, delay / 4))  # backoff + jitter
    raise AssertionError("unreachable")
