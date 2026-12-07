"""Tracing abstraction for agent runs."""
from abc import ABC, abstractmethod
from typing import Any, Literal


class Tracer(ABC):
    @abstractmethod
    def log(
        self,
        kind: Literal["model", "tool", "submit", "error"],
        name: str,
        input: Any,
        output: Any,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        latency_ms: int | None = None,
        error: str | None = None,
    ) -> None: ...

    @abstractmethod
    def summary(self) -> dict:
        """Keys: steps, model_calls, tool_calls, tokens_in, tokens_out, latency_ms,
        cost_usd (notional, at list price; 0.0 when the tracer has no pricing)."""

    @property
    @abstractmethod
    def location(self) -> str: ...
