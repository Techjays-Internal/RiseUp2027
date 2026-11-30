"""Execution trace for a single agent run.

Collects model calls, tool calls, errors and the final answer, and renders them
as readable text or JSON for debugging.
"""

import json
import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger("fundlens.trace")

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


@dataclass
class ToolCallRecord:
    iteration: int
    tool_call_id: str
    name: str
    arguments: Any
    status: str  # "ok" | "error"
    result: dict
    latency_ms: float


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

    # ----- recording -----

    def record_model_call(self, record: ModelCallRecord) -> None:
        self.model_calls.append(record)
        logger.info(
            "run=%s model_call iteration=%d latency_ms=%.0f finish=%s tools=%s",
            self.run_id, record.iteration, record.latency_ms, record.finish_reason,
            [t["name"] for t in record.requested_tools],
        )

    def record_tool_call(self, record: ToolCallRecord) -> None:
        self.tool_calls.append(record)
        logger.info(
            "run=%s tool_call name=%s status=%s latency_ms=%.0f",
            self.run_id, record.name, record.status, record.latency_ms,
        )

    def record_error(self, message: str) -> None:
        self.errors.append(message)
        logger.warning("run=%s error=%s", self.run_id, message)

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
        data["summary"] = {
            "model_call_count": self.model_call_count,
            "tool_call_count": self.tool_call_count,
            "total_model_latency_ms": self.total_model_latency_ms,
            "total_tool_latency_ms": self.total_tool_latency_ms,
            "token_usage": self.token_usage,
        }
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
                lines.append(
                    f"           TOOL  {tc.name}({json.dumps(tc.arguments, ensure_ascii=False)})  "
                    f"status={tc.status}  {tc.latency_ms:.0f} ms"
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
        if self.errors:
            lines.append("Errors:")
            lines += [f"  - {e}" for e in self.errors]
        lines.append("=" * 70)
        return "\n".join(lines)
