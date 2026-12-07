"""Retry with exponential backoff, for calls to things outside the agent (LLM, OCR).

Only errors that can go away on their own are retried (a dropped connection, a timeout, a busy
server). Errors that will happen again the same way (bad arguments, a missing file, a 400 from
the API) are raised at once, because retrying them only wastes time.
"""

import random
import time

from .config import RETRY_BASE_DELAY_S


def backoff_delay(attempt: int, base: float = RETRY_BASE_DELAY_S) -> float:
    """Wait before retry number `attempt` (1, 2, ...): base, 2x base, 4x base ... + up to 25% jitter."""
    return round(base * 2 ** (attempt - 1) * (1 + random.random() * 0.25), 2)


def with_retries(fn, *, attempts: int, is_retryable, on_retry=None, sleep=time.sleep):
    """Call fn() up to `attempts` times. Retry only when is_retryable(error) is True.

    on_retry(attempt, error, delay) is called before each wait (used to write it to the trace).
    The last error is raised if every attempt fails.
    """
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as e:
            if attempt == attempts or not is_retryable(e):
                raise
            delay = backoff_delay(attempt)
            if on_retry:
                on_retry(attempt, e, delay)
            sleep(delay)
