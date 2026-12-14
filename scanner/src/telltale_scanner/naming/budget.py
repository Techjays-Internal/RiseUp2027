"""One budgeted, fail-soft gateway for the scanner's LLM calls (naming and discovery fallback).

Every call goes through ``telltale_core.llm``. Failures never raise into the scan:
the caller gets ``None`` and falls back to rules. A per-scan budget caps spend (M07-Q3).

H03 (Telltale's own harness, ``docs/harness/README.md``):

- retries with backoff on retryable errors only (``harness.retry_*``, ``RetryPolicy``);
- schema-validated output: ``llm.complete_structured`` validates every reply against the
  call's JSON schema and re-asks once with the validation error (``harness.repair_retries``),
  then the call fails cleanly (``LLMSchemaError`` → rule fallback);
- the run's cost cap (``harness.max_cost_usd``, via ``RunGuard``): a call that would pass it
  is not made, and the run stops cleanly;
- every attempt is a span in Telltale's self-trace (``SelfWatch``), with the node, model,
  tokens, cost, retries and error type;
- tool output is untrusted: the repo data a prompt carries is checked by Telltale's own
  prompt_injection sensor *before* the call. With ``harness.injection_policy: rule_names``
  (default) a flagged prompt is not sent; the caller falls back to rules (names come from the
  code, never from the injected text) and the endpoints are marked needs_review.
  ``flag_only`` sends it anyway and only records the finding.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

import structlog

from telltale_core import llm
from telltale_core.retry import RetryPolicy

# LLM call purpose -> graph node (cost and latency per node, H03-T05)
PURPOSE_NODE = {
    "naming": "name",
    "discovery": "discover_fallback",
    "plan": "plan",
    "parse_mapping": "patch",
}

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
    model: str | None = None  # H03: cost per model
    node: str | None = None  # H03: cost per graph node
    error_type: str | None = None  # H03: LLMTimeout, LLMSchemaError, ... (failure analysis)
    retries: int = 0  # H03: backoff retries inside this call
    repair: bool = False  # H03: this attempt was a repair re-ask


@dataclass
class LLMRunner:
    model: str | None
    budget_usd: float
    timeout_s: float = 180.0
    calls: list[CallRecord] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unavailable: bool = False
    retry: RetryPolicy | None = None  # H03: None = one attempt (M07 behaviour)
    repair: int = 0  # H03: schema-repair re-asks per call
    guard: Any = None  # H03: RunGuard (cost cap), set per scan
    watch: Any = None  # H03: SelfWatch (self-trace), set per scan
    sleep: Any = None  # H03: injectable backoff sleep (tests)
    injection_policy: str = "rule_names"  # H03: rule_names | flag_only (harness.injection_policy)
    injections: list[dict[str, Any]] = field(default_factory=list)  # H03: flagged prompts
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

    def estimate_next_usd(self) -> float:
        """Cost of the next call, for the cost cap: the dearest call so far (0 before any)."""
        return max((c.cost_usd for c in self.calls if c.ok), default=0.0)

    def call(
        self, purpose: str, prompt: str, schema: dict[str, Any], system: str
    ) -> llm.LLMResult | None:
        """Run one call; ``None`` when there is no model, no budget, the run's cost cap would
        be passed, or the call failed (after retries and one schema repair)."""
        if not self.model:
            return None
        if self.unavailable:
            return None
        node = PURPOSE_NODE.get(purpose, purpose)
        if self.guard is not None and not self.guard.allow_llm(
            self.cost_usd, self.estimate_next_usd(), node
        ):
            self._warn_once(f"{self.guard.stop_reason}; no further LLM calls this run")
            return None
        remaining = self.remaining()
        if remaining <= 0:
            self._warn_once(
                f"LLM budget ${self.budget_usd:.2f} reached; remaining items use rule-based "
                "results (needs_review)"
            )
            return None
        if self.guard is not None:
            remaining = min(remaining, self.guard.remaining_usd(self.cost_usd))
        flagged = self.watch.repo_data(purpose, prompt) if self.watch is not None else []
        if flagged:
            hit = {
                "purpose": purpose,
                "node": node,
                "severity": flagged[0]["severity"],
                "excerpt": flagged[0]["excerpt"],
                "action": "skipped" if self.injection_policy == "rule_names" else "sent",
            }
            with self._lock:
                self.injections.append(hit)
            if self.injection_policy == "rule_names":
                self._warn_once(
                    f"{purpose}: Telltale's prompt_injection sensor flagged the repo data for "
                    "this prompt; the call was not sent and rule-based results are used "
                    "(needs review)"
                )
                return None
        attempts = 0

        def on_attempt(result: llm.LLMResult, errors: list[str]) -> None:
            nonlocal attempts
            attempts += 1
            rec = CallRecord(
                purpose,
                ok=not errors,
                tokens_in=result.input_tokens,
                tokens_out=result.output_tokens,
                cost_usd=result.cost_usd,
                latency_ms=result.latency_ms,
                error="; ".join(errors[:2]) or None,
                model=self.model,
                node=node,
                error_type="LLMSchemaError" if errors else None,
                retries=len(result.extra.get("retries") or []),
                repair=attempts > 1,
            )
            with self._lock:
                self.calls.append(rec)
            self._trace(purpose, prompt, result.text, rec, data_recorded=True)

        kwargs: dict[str, Any] = {}
        if self.sleep is not None:
            kwargs["sleep"] = self.sleep
        try:
            result = llm.complete_structured(
                self.model,
                prompt,
                schema,
                system=system,
                timeout_s=self.timeout_s,
                max_budget_usd=remaining if llm.is_claude_code(self.model) else None,
                retry=self.retry,
                repair=self.repair,
                on_attempt=on_attempt,
                **kwargs,
            )
        except llm.LLMUnavailable as exc:
            self.unavailable = True
            self._warn_once(f"{exc}; using rule-based results (hint: {exc.hint})")
            self._failed(purpose, prompt, node, exc)
            return None
        except llm.LLMSchemaError as exc:
            self._warn_once(
                f"{purpose}: invalid model output after {self.repair} repair re-ask(s): "
                f"{'; '.join(exc.errors[:2])}; using rule-based results"
            )
            return None
        except llm.LLMError as exc:
            hint = f" (hint: {exc.hint})" if exc.hint else ""
            tries = f" after {len(exc.retries)} retries" if exc.retries else ""
            self._warn_once(
                f"{purpose}: model call failed{tries}: {exc}{hint}; using rule-based results"
            )
            self._failed(purpose, prompt, node, exc)
            return None
        return result

    def _failed(self, purpose: str, prompt: str, node: str, exc: llm.LLMError) -> None:
        rec = CallRecord(
            purpose,
            ok=False,
            error=str(exc),
            model=self.model,
            node=node,
            error_type=type(exc).__name__,
            retries=len(getattr(exc, "retries", []) or []),
        )
        with self._lock:
            self.calls.append(rec)
        self._trace(purpose, prompt, "", rec)

    def _trace(
        self, purpose: str, prompt: str, reply: str, rec: CallRecord, data_recorded: bool = True
    ) -> None:
        if self.watch is not None:
            self.watch.llm_call(
                purpose, prompt, reply, model=self.model, call=rec, data_recorded=data_recorded
            )

    def summary(self, purpose: str | None = None) -> dict[str, Any]:
        calls = [c for c in self.calls if purpose is None or c.purpose == purpose]
        return {
            "calls": len(calls),
            "failed": sum(1 for c in calls if not c.ok),
            "retries": sum(c.retries for c in calls),
            "repairs": sum(1 for c in calls if c.repair),
            "tokens_in": sum(c.tokens_in for c in calls),
            "tokens_out": sum(c.tokens_out for c in calls),
            "cost_usd": round(sum(c.cost_usd for c in calls), 6),
        }
