"""Per-run spending limits: a cost cap, with a token cap behind it for models whose price is unknown.

Checked before each model call, so a run can overshoot by at most one call (plus the final call that asks
for a partial report). A normal run costs about $0.005; the default $0.50 is for a runaway, not for tuning.
"""
from __future__ import annotations

import os

DEFAULT_MAX_COST_USD = 0.50
DEFAULT_MAX_TOKENS = 1_000_000


def _env(name: str, default, cast):
    try:
        v = cast(os.environ[name])
        return v if v > 0 else default
    except (KeyError, ValueError):
        return default


class BudgetExceeded(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class Budget:
    def __init__(self, max_cost: float | None = None, max_tokens: int | None = None):
        self.max_cost = max_cost if max_cost is not None else _env("SHERLOG_MAX_COST_USD", DEFAULT_MAX_COST_USD, float)
        self.max_tokens = max_tokens if max_tokens is not None else _env("SHERLOG_MAX_TOKENS", DEFAULT_MAX_TOKENS, int)
        self.spent: float | None = None     # None until a call reports a price
        self.tokens = 0

    def add(self, cost: float | None, tokens: int = 0) -> None:
        self.tokens += tokens or 0
        if cost is not None:
            self.spent = (self.spent or 0.0) + cost

    def exceeded(self) -> str | None:
        if self.spent is not None and self.spent >= self.max_cost:
            return f"cost ${self.spent:.4f} reached the ${self.max_cost:.2f} cap"
        if self.tokens >= self.max_tokens:
            return f"{self.tokens:,} tokens reached the {self.max_tokens:,} token cap"
        return None
