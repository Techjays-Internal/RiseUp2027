"""Execution trace for a single agent run.

Collects model calls, tool calls, errors and the final answer, and renders them
as readable text or JSON for debugging.
"""

import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services.structured_logging import log_event

logger = logging.getLogger("fundlens.trace")

# Week 2 Day 4: how each trace event is logged: (component, operation, level).
# Exactly one WARNING per failure: a failed tool call warns once (tool_end); its validation,
# retry, cache and limit events stay at INFO. run_end warns only for failures nothing else warned about.
_EVENT_LOG = {
    "run_start": ("agent", "run", logging.INFO),
    "run_end": ("agent", "run", logging.INFO),
    "model_call_start": ("model", "chat", logging.INFO),
    "model_call_end": ("model", "chat", logging.INFO),
    "model_call_failed": ("model", "chat", logging.WARNING),
    "model_response_incomplete": ("model", "chat", logging.INFO),
    "finish_reason_missing": ("model", "chat", logging.INFO),
    "tool_start": ("tools", "execute", logging.INFO),
    "tool_validation": ("tools", "validate", logging.INFO),
    "tool_cache": ("tools", "cache", logging.INFO),
    "tool_end": ("tools", "execute", logging.INFO),
    "tool_limit_reached": ("run_control", "admit", logging.INFO),
    "run_deadline_exceeded": ("run_control", "deadline", logging.INFO),
    "provider_attempt_failed": ("provider", "http_get", logging.INFO),
    "context_trimmed": ("context", "trim", logging.INFO),
    "loop_detected": ("run_control", "loop_detection", logging.INFO),
    "run_budget_exceeded": ("run_control", "budget", logging.INFO),
    "context_limit_exceeded": ("context", "trim", logging.INFO),
    "grounding_check": ("grounding", "check", logging.INFO),
}
_RENAMES = {"tool": "tool_name", "attempt": "retry_attempt", "latency_ms": "duration_ms"}
# model_call_failed / grounding_check already logged the warning for these
_ALREADY_WARNED = {"model_error", "grounding_failed"}

USAGE_UNAVAILABLE = "unavailable"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@dataclass
class ModelCallRecord:
    iteration: int
    latency_ms: float
    finish_reason: str | None
    usage: dict | str  # dict of token counts, or "unavailable"
    requested_tools: list[dict]
    content_preview: str | None
    response_model: str | None = None  # Week 2 Day 4: model id reported by the gateway, if any


@dataclass
class ToolCallRecord:
    iteration: int
    tool_call_id: str
    name: str
    arguments: Any
    status: str  # "ok" | "error"
    result: dict
    latency_ms: float
    # Week 2 Day 2 (defaults keep Week 1 constructions working)
    validation: str = "not_run"            # passed | failed | not_run
    validation_ms: float = 0.0
    error_category: str | None = None      # validation | provider | timeout | rate_limit | data | ...
    attempts: list[dict] = field(default_factory=list)  # provider HTTP attempts, no URLs or keys
    cache: str = "not_used"                # Week 2 Day 3: hit | miss | not_used


@dataclass
class RunTrace:
    question: str
    model: str
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_at: str = field(default_factory=_now)
    ended_at: str | None = None
    status: str = "running"
    model_calls: list[ModelCallRecord] = field(default_factory=list)
    tool_calls: list[ToolCallRecord] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    final_answer: str | None = None
    # Thursday additions (defaults keep Tuesday's raw loop unchanged)
    agent: str = "raw"            # "raw" (Tuesday loop) or "langgraph"
    framework: str = "none"       # e.g. "langgraph 1.2.25"
    steps: list[dict] = field(default_factory=list)  # framework steps: {"node", "at_ms"}
    wall_ms: float | None = None
    # Week 2 Day 2: reliability events and the final failure classification
    events: list[dict] = field(default_factory=list)  # {"at_ms", "event", ...}
    failure: dict | None = None  # {"category", "type", "message"} when the run did not complete
    # Week 2 Day 3: RunControl.snapshot() at the end of the run (limits, counters, cache, retries).
    # Saved once, under summary.execution, so there is a single copy of each counter in the JSON.
    execution: dict = field(default_factory=dict)
    # Week 2 Day 4: saved under summary.usage / summary.context / summary.grounding (one copy each)
    usage: dict = field(default_factory=dict)
    context: dict = field(default_factory=dict)
    grounding: dict = field(default_factory=dict)
    _t0: float = field(default_factory=time.perf_counter, repr=False, compare=False)
    # True: Week 1 free-text log lines (raw loop, which has no events). The LangGraph agent sets
    # False and logs through structured events only, so one failure is not logged twice.
    _legacy_logging: bool = field(default=True, repr=False, compare=False)

    # ----- recording -----

    def record_model_call(self, record: ModelCallRecord) -> None:
        self.model_calls.append(record)
        if self._legacy_logging:
            logger.info(
            "run=%s model_call iteration=%d latency_ms=%.0f finish=%s tools=%s",
                self.run_id, record.iteration, record.latency_ms, record.finish_reason,
                [t["name"] for t in record.requested_tools],
            )

    def record_tool_call(self, record: ToolCallRecord) -> None:
        self.tool_calls.append(record)
        if self._legacy_logging:
            logger.info(
                "run=%s tool_call name=%s status=%s latency_ms=%.0f",
                self.run_id, record.name, record.status, record.latency_ms,
            )

    def record_error(self, message: str) -> None:
        self.errors.append(message)
        if self._legacy_logging:
            logger.warning("run=%s error=%s", self.run_id, message)

    def record_event(self, event: str, log: bool = True, **fields) -> None:
        """Append a timestamped event (ms since the trace started) and log it as a structured line.

        Never pass secrets, prompts or raw provider bodies. `log=False` keeps an event in the trace
        only (used when another component already logged the same fact).
        """
        self.events.append({"at_ms": round((time.perf_counter() - self._t0) * 1000, 1), "event": event, **fields})
        if log:
            self._log_event(event, fields)

    def _log_event(self, event: str, fields: dict) -> None:
        component, operation, level = _EVENT_LOG.get(event, ("agent", event, logging.INFO))
        failed = fields.get("status") in ("error", "failed")
        if event == "tool_end" and failed:
            level = logging.WARNING
        elif event == "grounding_check" and fields.get("potential_mismatch"):
            level = logging.WARNING
        elif event == "run_end" and fields.get("status") not in ("completed", *_ALREADY_WARNED):
            level = logging.ERROR if fields.get("status") == "internal_error" else logging.WARNING
        shaped = {_RENAMES.get(k, k): v for k, v in fields.items()}
        log_event(logger, event, level, run_id=self.run_id, component=component, operation=operation, **shaped)

    def record_step(self, node: str, at_ms: float) -> None:
        self.steps.append({"node": node, "at_ms": round(at_ms, 1)})

    def finish(self, status: str, final_answer: str | None) -> None:
        self.status = status
        self.final_answer = final_answer
        self.ended_at = _now()

    # ----- summaries -----

    @property
    def model_call_count(self) -> int:
        return len(self.model_calls)

    @property
    def tool_call_count(self) -> int:
        return len(self.tool_calls)

    @property
    def total_model_latency_ms(self) -> float:
        return round(sum(c.latency_ms for c in self.model_calls), 1)

    @property
    def total_tool_latency_ms(self) -> float:
        return round(sum(c.latency_ms for c in self.tool_calls), 1)

    @property
    def token_usage(self) -> dict | str:
        """Summed token usage, or 'unavailable' if any model call lacked usage."""
        if not self.model_calls or any(not isinstance(c.usage, dict) for c in self.model_calls):
            return USAGE_UNAVAILABLE
        totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        for call in self.model_calls:
            for key in totals:
                totals[key] += call.usage.get(key) or 0
        return totals

    def to_dict(self) -> dict:
        data = asdict(self)
        data.pop("_t0", None)
        data.pop("_legacy_logging", None)
        execution = data.pop("execution", None)
        extras = {name: data.pop(name, None) for name in ("usage", "context", "grounding")}
        data["summary"] = {
            "model_call_count": self.model_call_count,
            "tool_call_count": self.tool_call_count,
            "total_model_latency_ms": self.total_model_latency_ms,
            "total_tool_latency_ms": self.total_tool_latency_ms,
            "token_usage": self.token_usage,
        }
        if execution:
            data["summary"]["execution"] = execution
        for name, value in extras.items():
            if value:
                data["summary"][name] = value
        return data

    def save(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.run_id}.json"
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False))
        return path

    def render_text(self, max_result_chars: int = 400) -> str:
        lines = [
            "=" * 70,
            f"TRACE  run_id={self.run_id}  agent={self.agent}  model={self.model}  status={self.status}",
            f"Started: {self.started_at}" + (f"   Framework: {self.framework}" if self.framework != "none" else ""),
            f"Question: {self.question}",
            "-" * 70,
        ]
        tool_calls_by_iteration: dict[int, list[ToolCallRecord]] = {}
        for tc in self.tool_calls:
            tool_calls_by_iteration.setdefault(tc.iteration, []).append(tc)

        for mc in self.model_calls:
            usage = mc.usage if isinstance(mc.usage, str) else (
                f"prompt={mc.usage.get('prompt_tokens')} completion={mc.usage.get('completion_tokens')} "
                f"total={mc.usage.get('total_tokens')}"
            )
            lines.append(
                f"[iter {mc.iteration}] MODEL  {mc.latency_ms:.0f} ms  finish={mc.finish_reason}  tokens: {usage}"
            )
            if not mc.requested_tools:
                lines.append("           -> final response")
            for tc in tool_calls_by_iteration.get(mc.iteration, []):
                result_text = json.dumps(tc.result, ensure_ascii=False)
                if len(result_text) > max_result_chars:
                    result_text = result_text[:max_result_chars] + f"... ({len(result_text)} chars)"
                extra = ""
                if tc.error_category:
                    extra += f"  category={tc.error_category}"
                if tc.cache == "hit":
                    extra += "  cache=hit"
                if len(tc.attempts) > 1:
                    extra += "  attempts=" + ",".join(a.get("outcome", "?") for a in tc.attempts)
                lines.append(
                    f"           TOOL  {tc.name}({json.dumps(tc.arguments, ensure_ascii=False)})  "
                    f"status={tc.status}  {tc.latency_ms:.0f} ms{extra}"
                )
                lines.append(f"                 result: {result_text}")

        usage = self.token_usage
        usage_text = usage if isinstance(usage, str) else (
            f"prompt={usage['prompt_tokens']} completion={usage['completion_tokens']} total={usage['total_tokens']}"
        )
        if self.steps:
            lines += ["-" * 70, "Graph path: " + " -> ".join(f"{st['node']}@{st['at_ms']:.0f}ms" for st in self.steps)]
        lines += [
            "-" * 70,
            (f"Wall time: {self.wall_ms:.0f} ms   " if self.wall_ms is not None else "") +
            f"Model calls: {self.model_call_count} ({self.total_model_latency_ms:.0f} ms)   "
            f"Tool calls: {self.tool_call_count} ({self.total_tool_latency_ms:.0f} ms)",
            f"Token usage: {usage_text}",
        ]
        if self.execution:
            ex, calls = self.execution, self.execution.get("tool_calls", {})
            lines.append(
                f"Execution: tool calls admitted={calls.get('admitted')} ok={calls.get('succeeded')} "
                f"failed={calls.get('failed')} stock={calls.get('stock_calls')} "
                f"limit_rejections={calls.get('rejected_limit')}   cache hits={ex['cache']['hits']} "
                f"misses={ex['cache']['misses']}   retries={ex.get('retries')}   "
                f"deadline={ex['limits']['run_timeout_seconds']:g}s"
                + (" (exceeded)" if ex.get("deadline_exceeded") else "")
            )
        if self.usage:
            cost = self.usage.get("cost") or {}
            cost_text = (f"estimated {cost['estimated_cost']} {cost.get('currency')} (estimate; {cost.get('pricing_source')})"
                         if cost.get("status") == "estimate" else f"unavailable ({cost.get('reason')})")
            lines.append(f"Usage: model={self.usage.get('model')} calls={self.usage.get('model_calls')} "
                         f"input={self.usage.get('input_tokens')} output={self.usage.get('output_tokens')} "
                         f"[{self.usage.get('usage_status')}]   cost: {cost_text}")
        if self.context:
            lines.append(f"Context: peak ~{self.context.get('peak_estimated_tokens')} of "
                         f"{self.context.get('budget_tokens')} estimated tokens   trims={self.context.get('trim_events')}"
                         + ("  (limit exceeded)" if self.context.get("limit_exceeded") else ""))
        if self.grounding:
            g = self.grounding
            lines.append("Grounding (heuristic, warn-only): " + (
                f"verified={g.get('verified')} potential_mismatch={g.get('potential_mismatch')} "
                f"unverifiable={g.get('unverifiable')}" if g.get("status") == "checked"
                else f"skipped ({g.get('reason')})"))
            for item in g.get("items", []):
                if item.get("status") == "potential_mismatch":
                    lines.append(f"  ! {item['text']} ({item['kind']}): {item.get('reason')}")
        if self.failure:
            lines.append(f"Failure: {self.failure.get('category')}/{self.failure.get('type')}")
        if self.errors:
            lines.append("Errors:")
            lines += [f"  - {e}" for e in self.errors]
        lines.append("=" * 70)
        return "\n".join(lines)
