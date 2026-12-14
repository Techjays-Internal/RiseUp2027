"""Retries for transient model errors, traced one event per failed attempt."""

import time
from collections.abc import Callable, Sequence
from typing import TypeVar

import openai
from langchain.agents.middleware import wrap_model_call

from support_resolver.config import Settings
from support_resolver.trace.tracer import Tracer

T = TypeVar("T")


def is_transient(exc: BaseException) -> bool:
    """Timeouts, connection failures, rate limits and server-side (5xx) errors are worth retrying."""
    if isinstance(exc, (openai.APITimeoutError, openai.APIConnectionError, openai.RateLimitError,
                        openai.InternalServerError)):
        return True
    return isinstance(exc, openai.APIStatusError) and exc.status_code >= 500


def call_with_retries(fn: Callable[[], T], *, tracer: Tracer, step: int, retries: int,
                      backoff: Sequence[float], sleep: Callable[[float], None] | None = None) -> T:
    """Call fn, retrying transient failures up to `retries` times.

    Each failed attempt that will be retried writes a model_retry event. A non-transient error, or
    the failure of the last attempt, is re-raised. Backoff reuses its last value when it runs short.
    """
    attempt = 0
    while True:
        t0 = time.perf_counter()
        try:
            return fn()
        except Exception as e:
            failed_ms = round((time.perf_counter() - t0) * 1000)
            if attempt >= retries or not is_transient(e):
                raise
            wait = backoff[min(attempt, len(backoff) - 1)] if backoff else 0.0
            attempt += 1
            tracer.event("model_retry", step=step, attempt=attempt, error=f"{type(e).__name__}: {e}", wait_s=wait,
                         latency_ms=failed_ms)
            (sleep or time.sleep)(wait)


def retry_middleware(tracer: Tracer, settings: Settings, step_fn: Callable[[], int],
                     sleep: Callable[[float], None] | None = None):
    """LangGraph wrap_model_call middleware that retries the model call; step_fn gives the logical step."""

    @wrap_model_call
    def retry(request, handler):
        return call_with_retries(lambda: handler(request), tracer=tracer, step=step_fn(),
                                 retries=settings.model_retries, backoff=settings.retry_backoff_s, sleep=sleep)

    return retry
