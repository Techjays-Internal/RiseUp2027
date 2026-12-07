"""Week 2 harness: the code around the model that keeps a run reliable.

- Retrier: retries transient model failures (SubAPI 504 timeouts, 429, 5xx, connection errors) with exponential
  backoff, and writes each retry to the trace. Non-transient errors (400, bad request) fail fast.
- simulate_failures: injects N fake 504s before the first real call, so the retry path can be shown live
  (CRA_SIMULATE_504=1) and tested without a flaky network.
Loop detection lives in Toolbox.dispatch (shared by every engine); the token budget is checked by each engine.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Callable

TRANSIENT_STATUS = {408, 409, 429, 500, 502, 503, 504}


class SimulatedTimeout(Exception):
    status_code = 504

    def __init__(self):
        super().__init__("504 simulated gateway timeout (CRA_SIMULATE_504)")


def is_transient(e: BaseException) -> bool:
    code = getattr(e, "status_code", None) or getattr(e, "status", None)
    if isinstance(code, int):
        return code in TRANSIENT_STATUS
    name = type(e).__name__
    return "Timeout" in name or "Connection" in name


@dataclass
class RetryPolicy:
    attempts: int = 3          # total tries, including the first
    base_s: float = 2.0        # backoff: base, 2*base, 4*base ... capped at max_s
    max_s: float = 20.0
    simulate_failures: int = 0
    sleep: Callable[[float], None] = field(default=time.sleep)

    def delay(self, attempt: int) -> float:
        return min(self.max_s, self.base_s * 2 ** (attempt - 1))


class Retrier:
    def __init__(self, tracer, policy: RetryPolicy, where: str = "model"):
        self.tracer, self.policy, self.where = tracer, policy, where
        self._to_inject = policy.simulate_failures

    def _attempt_failed(self, e: BaseException, attempt: int) -> float:
        """Returns how long to wait before the next try, or re-raises when we should give up."""
        if not is_transient(e) or attempt >= self.policy.attempts:
            raise e
        delay = self.policy.delay(attempt)
        self.tracer.retry_step(self.where, attempt, f"{type(e).__name__}: {e}", delay)
        return delay

    def _maybe_inject(self) -> None:
        if self._to_inject > 0:
            self._to_inject -= 1
            raise SimulatedTimeout()

    def call(self, fn: Callable, *args, **kwargs):
        attempt = 0
        while True:
            attempt += 1
            try:
                self._maybe_inject()
                return fn(*args, **kwargs)
            except Exception as e:
                self.policy.sleep(self._attempt_failed(e, attempt))

    async def acall(self, fn: Callable, *args, **kwargs):
        attempt = 0
        while True:
            attempt += 1
            try:
                self._maybe_inject()
                return await fn(*args, **kwargs)
            except Exception as e:
                delay = self._attempt_failed(e, attempt)
                if self.policy.sleep is time.sleep:
                    await asyncio.sleep(delay)
                else:
                    self.policy.sleep(delay)


def retrier_for(settings, tracer) -> Retrier:
    return Retrier(tracer, RetryPolicy(attempts=settings.retries, base_s=settings.retry_base_s,
                                       simulate_failures=settings.simulate_504))


def over_budget(tracer, settings) -> bool:
    used = tracer._s["prompt_tokens"] + tracer._s["completion_tokens"]
    return bool(settings.max_tokens) and used >= settings.max_tokens


def budget_message(settings) -> str:
    return (f"STOPPED: token budget ({settings.max_tokens}) used up before finishing. "
            "Changes applied so far are in the log.")
