"""RunBudget: one place for every per-run cap (steps, LLM calls, cost, wall time).

Caps are checked BEFORE each LLM call or model-path tool step. The first cap hit stops the run for good:
every later check raises under that same cap, so no more LLM calls are made, the deterministic fallback
finishes any open investigation and the report uses the template. The verdict is still the code's.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from ..llm import LLMBudgetExceeded

Cap = Literal["steps", "run_steps", "llm_calls", "cost", "wall_time"]
FIRST_CALL_ESTIMATE_USD = 0.01


class BudgetExceeded(LLMBudgetExceeded):
    """A run cap was hit. Subclasses LLMBudgetExceeded, so existing `except` sites still catch it."""

    def __init__(self, cap: Cap, value: float, limit: float, first: bool):
        super().__init__(f"run budget exceeded: {cap} ({value:g} / limit {limit:g})")
        self.cap, self.value, self.limit = cap, value, limit
        self.first = first  # True only for the raise that stopped the run (emit budget_stop once)


@dataclass
class RunBudget:
    max_steps: int = 4
    max_run_steps: int = 12
    max_llm_calls: int = 12
    max_cost_usd: float = 0.10
    max_run_seconds: float = 300.0
    # Looked up at construction (not class definition) so tests can swap the module's clock.
    clock: Callable[[], float] = field(default_factory=lambda: time.perf_counter)
    run_steps: int = 0
    llm_calls: int = 0
    cost_usd: float = 0.0
    stopped: Cap | None = None
    _stop: tuple[float, float] = (0.0, 0.0)
    _t0: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self._t0 = self.clock()

    @classmethod
    def from_settings(cls, s: Any) -> "RunBudget":
        return cls(max_steps=s.max_steps, max_run_steps=s.max_run_steps, max_llm_calls=s.max_llm_calls,
                   max_cost_usd=s.max_cost_usd, max_run_seconds=s.max_run_seconds)

    def _raise(self, cap: Cap, value: float, limit: float) -> None:
        self.stopped, self._stop = cap, (value, limit)
        raise BudgetExceeded(cap, value, limit, first=True)

    def _check_stopped_and_time(self) -> None:
        if self.stopped is not None:
            raise BudgetExceeded(self.stopped, *self._stop, first=False)
        elapsed = self.clock() - self._t0
        if elapsed >= self.max_run_seconds:
            self._raise("wall_time", round(elapsed, 1), self.max_run_seconds)

    def remaining_seconds(self) -> float:
        return self.max_run_seconds - (self.clock() - self._t0)

    def check_wait(self, wait: float) -> None:
        """Before a retry sleep: stop (wall_time) if the run is out of time or `wait` seconds would not fit."""
        self._check_stopped_and_time()
        remaining = self.remaining_seconds()
        if remaining < wait:
            self._raise("wall_time", round(self.max_run_seconds - remaining, 1), self.max_run_seconds)

    def check_llm(self) -> None:
        self._check_stopped_and_time()
        if self.llm_calls >= self.max_llm_calls:
            self._raise("llm_calls", self.llm_calls, self.max_llm_calls)
        estimate = self.cost_usd / self.llm_calls if self.llm_calls else FIRST_CALL_ESTIMATE_USD
        if self.cost_usd + estimate > self.max_cost_usd:
            self._raise("cost", round(self.cost_usd + estimate, 6), self.max_cost_usd)

    def record_llm(self, cost: float) -> None:
        self.llm_calls += 1
        self.cost_usd += cost

    def check_step(self) -> None:
        self._check_stopped_and_time()
        if self.run_steps >= self.max_run_steps:
            self._raise("run_steps", self.run_steps, self.max_run_steps)

    def record_step(self) -> None:
        self.run_steps += 1

    def usage(self) -> dict[str, Any]:
        return {"run_steps": self.run_steps, "llm_calls": self.llm_calls, "cost_usd": round(self.cost_usd, 6),
                "seconds": round(self.clock() - self._t0, 3), "stopped": self.stopped,
                "caps": {"steps": self.max_steps, "run_steps": self.max_run_steps, "llm_calls": self.max_llm_calls,
                         "cost_usd": self.max_cost_usd, "seconds": self.max_run_seconds}}
