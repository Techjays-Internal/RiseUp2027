"""Step-by-step trace of every run: model calls, tool calls, results, tokens and latency.

A LangChain callback handler collects events while the graph runs; `write()` saves them as
JSON Lines in traces/<run_id>.jsonl (one event per line, plus a run_start and run_end line).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler


def _clip(value: Any, limit: int = 4000) -> Any:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit] + "...[truncated]"


class TraceRecorder(BaseCallbackHandler):
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self.events: list[dict] = []
        self._started: dict[UUID, tuple[float, dict]] = {}

    # --- model calls --------------------------------------------------------
    def on_chat_model_start(self, serialized, messages, *, run_id: UUID, **kwargs) -> None:
        self._started[run_id] = (time.perf_counter(), {"messages_in": len(messages[0]) if messages else 0})

    def on_llm_end(self, response, *, run_id: UUID, **kwargs) -> None:
        start, meta = self._started.pop(run_id, (time.perf_counter(), {}))
        message = response.generations[0][0].message
        usage = getattr(message, "usage_metadata", None) or {}
        self._add({
            "type": "model_call",
            "latency_ms": round((time.perf_counter() - start) * 1000),
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "tool_calls": [{"name": c["name"], "args": c["args"]} for c in getattr(message, "tool_calls", [])],
            "content": _clip(message.content),
            **meta,
        })

    def on_llm_error(self, error, *, run_id: UUID, **kwargs) -> None:
        start, _ = self._started.pop(run_id, (time.perf_counter(), {}))
        self._add({"type": "model_error", "latency_ms": round((time.perf_counter() - start) * 1000), "error": repr(error)})

    # --- tool calls ---------------------------------------------------------
    def on_tool_start(self, serialized, input_str, *, run_id: UUID, inputs=None, **kwargs) -> None:
        self._started[run_id] = (time.perf_counter(), {"name": (serialized or {}).get("name"), "args": inputs or input_str})

    def on_tool_end(self, output, *, run_id: UUID, **kwargs) -> None:
        start, meta = self._started.pop(run_id, (time.perf_counter(), {}))
        content = getattr(output, "content", output)
        self._add({"type": "tool_call", "latency_ms": round((time.perf_counter() - start) * 1000), **meta, "result": _clip(content)})

    def on_tool_error(self, error, *, run_id: UUID, **kwargs) -> None:
        start, meta = self._started.pop(run_id, (time.perf_counter(), {}))
        self._add({"type": "tool_error", "latency_ms": round((time.perf_counter() - start) * 1000), **meta, "error": repr(error)})

    # --- output ---------------------------------------------------------------
    def _add(self, event: dict) -> None:
        self.events.append({"step": len(self.events) + 1, **event})

    def totals(self) -> dict:
        model = [e for e in self.events if e["type"] == "model_call"]
        return {
            "model_calls": len(model),
            "tool_calls": sum(1 for e in self.events if e["type"] in ("tool_call", "tool_error")),
            "input_tokens": sum(e["input_tokens"] or 0 for e in model),
            "output_tokens": sum(e["output_tokens"] or 0 for e in model),
            "model_latency_ms": sum(e["latency_ms"] for e in model),
        }

    def write(self, trace_dir: Path, start: dict, end: dict) -> Path:
        trace_dir.mkdir(parents=True, exist_ok=True)
        path = trace_dir / f"{self.run_id}.jsonl"
        with path.open("w") as f:
            f.write(json.dumps({"type": "run_start", "run_id": self.run_id, **start}, default=str) + "\n")
            for event in self.events:
                f.write(json.dumps(event, default=str) + "\n")
            f.write(json.dumps({"type": "run_end", "run_id": self.run_id, **end, **self.totals()}, default=str) + "\n")
        return path
