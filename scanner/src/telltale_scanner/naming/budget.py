"""One budgeted, fail-soft gateway for the scanner's LLM calls (naming and discovery fallback).

Every call goes through ``telltale_core.llm.complete``. Failures never raise into the scan:
the caller gets ``None`` and falls back to rules. A per-scan budget caps spend (M07-Q3).
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

import structlog

from telltale_core import llm

log = structlog.get_logger("telltale.scanner")


@dataclass
class CallRecord:
    purpose: str
    ok: bool
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    error: str | None = None


@dataclass
class LLMRunner:
    model: str | None
    budget_usd: float
    timeout_s: float = 180.0
    calls: list[CallRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unavailable: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def enabled(self) -> bool:
        return bool(self.model) and not self.unavailable

    @property
    def cost_usd(self) -> float:
        return round(sum(c.cost_usd for c in self.calls), 6)

    @property
    def tokens_in(self) -> int:
        return sum(c.tokens_in for c in self.calls)

    @property
    def tokens_out(self) -> int:
        return sum(c.tokens_out for c in self.calls)

    def remaining(self) -> float:
        return max(0.0, self.budget_usd - self.cost_usd)

    def _warn_once(self, message: str) -> None:
        with self._lock:
            if message not in self.warnings:
                self.warnings.append(message)
                log.warning(message)

    def call(
        self, purpose: str, prompt: str, schema: dict[str, Any], system: str
    ) -> llm.LLMResult | None:
        """Run one call; ``None`` when there is no model, no budget, or the call failed."""
        if not self.model:
            return None
        if self.unavailable:
            return None
        remaining = self.remaining()
        if remaining <= 0:
            self._warn_once(
                f"LLM budget ${self.budget_usd:.2f} reached; remaining items use rule-based "
                "results (needs_review)"
            )
            return None
        try:
            result = llm.complete(
                self.model,
                prompt,
                schema,
                system=system,
                timeout_s=self.timeout_s,
                max_budget_usd=remaining if llm.is_claude_code(self.model) else None,
            )
        except llm.LLMUnavailable as exc:
            self.unavailable = True
            self._warn_once(f"{exc}; using rule-based results (hint: {exc.hint})")
            with self._lock:
                self.calls.append(CallRecord(purpose, ok=False, error=str(exc)))
            return None
        except llm.LLMError as exc:
            hint = f" (hint: {exc.hint})" if exc.hint else ""
            self._warn_once(f"{purpose}: model call failed: {exc}{hint}; using rule-based results")
            with self._lock:
                self.calls.append(CallRecord(purpose, ok=False, error=str(exc)))
            return None
        with self._lock:
            self.calls.append(
                CallRecord(
                    purpose,
                    ok=True,
                    tokens_in=result.input_tokens,
                    tokens_out=result.output_tokens,
                    cost_usd=result.cost_usd,
                    latency_ms=result.latency_ms,
                )
            )
        return result

    def summary(self, purpose: str | None = None) -> dict[str, Any]:
        calls = [c for c in self.calls if purpose is None or c.purpose == purpose]
        return {
            "calls": len(calls),
            "failed": sum(1 for c in calls if not c.ok),
            "tokens_in": sum(c.tokens_in for c in calls),
            "tokens_out": sum(c.tokens_out for c in calls),
            "cost_usd": round(sum(c.cost_usd for c in calls), 6),
        }
