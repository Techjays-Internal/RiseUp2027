"""Step-by-step run traces: one JSONL file per run in traces/.

Each line is an event: run_start, model_call, tool_call, error, run_end.
model_call carries model, tokens, latency and estimated cost; tool_call carries
args, (truncated) result and latency; run_end carries the totals.
Local files are the source of truth the evaluator can read; LangSmith tracing is
optional on top (set LANGSMITH_TRACING=true in .env for the Deep Agents build).
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from .config import TRACE_DIR, estimate_cost

MAX_RESULT_CHARS = 2000


def _short(v: Any, n: int = MAX_RESULT_CHARS) -> Any:
    s = v if isinstance(v, str) else json.dumps(v, default=str)
    return s if len(s) <= n else s[:n] + f"...[truncated {len(s) - n} chars]"


class Tracer:
    def __init__(self, agent: str, model: str, trace_dir: Path = TRACE_DIR, meta: dict | None = None):
        self.run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.agent, self.model = agent, model
        trace_dir.mkdir(parents=True, exist_ok=True)
        self.path = trace_dir / f"{self.run_id}_{agent}.jsonl"
        self.t0 = time.perf_counter()
        self.step = 0
        self.totals = {"model_calls": 0, "tool_calls": 0, "tool_errors": 0, "input_tokens": 0,
                       "output_tokens": 0, "cost_usd": 0.0}
        self.tools_called: list[str] = []
        self.emit("run_start", agent=agent, model=model, **(meta or {}))

    def emit(self, type_: str, **fields: Any) -> None:
        event = {"ts": datetime.now(timezone.utc).isoformat(), "run_id": self.run_id, "step": self.step,
                 "type": type_, **fields}
        with self.path.open("a") as f:
            f.write(json.dumps(event, default=str) + "\n")

    def model_call(self, model: str, input_tokens: int, output_tokens: int, latency_ms: float, **extra: Any) -> None:
        self.step += 1
        cost = estimate_cost(model, input_tokens, output_tokens)
        self.totals["model_calls"] += 1
        self.totals["input_tokens"] += input_tokens
        self.totals["output_tokens"] += output_tokens
        self.totals["cost_usd"] = round(self.totals["cost_usd"] + cost, 6)
        self.emit("model_call", model=model, input_tokens=input_tokens, output_tokens=output_tokens,
                  latency_ms=round(latency_ms, 1), cost_usd=cost, **extra)

    def tool_call(self, name: str, args: Any, result: Any, latency_ms: float, error: str | None = None, **extra: Any) -> None:
        self.step += 1
        self.totals["tool_calls"] += 1
        self.tools_called.append(name)
        if error:
            self.totals["tool_errors"] += 1
        self.emit("tool_call", name=name, args=args, result=_short(result), latency_ms=round(latency_ms, 1), error=error, **extra)

    def end(self, status: str, output: Any = None) -> dict:
        summary = {**self.totals, "steps": self.step, "latency_ms": round((time.perf_counter() - self.t0) * 1000, 1),
                   "status": status, "tools_called": self.tools_called, "trace_file": str(self.path)}
        self.emit("run_end", **summary, output=output)
        return summary


class LangChainTraceHandler(BaseCallbackHandler):
    """Bridges LangChain/LangGraph callbacks (used by Deep Agents) into a Tracer."""

    def __init__(self, tracer: Tracer):
        self.tracer = tracer
        self._starts: dict[Any, tuple[float, dict]] = {}

    # model calls
    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kw):
        self._starts[run_id] = (time.perf_counter(), metadata or {})

    def on_llm_end(self, response, *, run_id, **kw):
        t0, meta = self._starts.pop(run_id, (time.perf_counter(), {}))
        usage, model, tool_calls, text = {}, meta.get("ls_model_name") or self.tracer.model, [], ""
        try:
            gen = response.generations[0][0]
            msg = getattr(gen, "message", None)
            usage = getattr(msg, "usage_metadata", None) or {}
            tool_calls = [tc["name"] for tc in (getattr(msg, "tool_calls", None) or [])]
            text = gen.text or ""
            model = (response.llm_output or {}).get("model_name") or getattr(msg, "response_metadata", {}).get("model_name") or model
        except (IndexError, AttributeError):
            pass
        self.tracer.model_call(model, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)),
                               (time.perf_counter() - t0) * 1000, requested_tools=tool_calls, text=_short(text, 500),
                               node=meta.get("langgraph_node"))

    def on_llm_error(self, error, *, run_id, **kw):
        self._starts.pop(run_id, None)
        self.tracer.emit("error", where="model", error=str(error))

    # tool calls
    def on_tool_start(self, serialized, input_str, *, run_id, inputs=None, **kw):
        name = (serialized or {}).get("name") or kw.get("name") or "tool"
        self._starts[run_id] = (time.perf_counter(), {"name": name, "args": inputs if inputs is not None else input_str})

    def on_tool_end(self, output, *, run_id, **kw):
        t0, meta = self._starts.pop(run_id, (time.perf_counter(), {"name": "tool", "args": None}))
        content = getattr(output, "content", output)
        self.tracer.tool_call(meta["name"], meta["args"], content, (time.perf_counter() - t0) * 1000)

    def on_tool_error(self, error, *, run_id, **kw):
        t0, meta = self._starts.pop(run_id, (time.perf_counter(), {"name": "tool", "args": None}))
        self.tracer.tool_call(meta["name"], meta["args"], None, (time.perf_counter() - t0) * 1000, error=str(error))
