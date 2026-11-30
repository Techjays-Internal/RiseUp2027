"""Step-by-step run trace: model calls, rule-engine calls, tokens and latency.

A `Tracer` is a LangChain callback handler. Pass it in the graph config and
every chat-model call is recorded with the graph node it ran in, the model,
wall-clock latency and token usage. The match node reports the rule-engine
call directly via `tool_call`. `write()` appends the run to traces/<ts>.jsonl
and `summary()` renders one line per step.
"""

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler

TRACE_DIR = Path("traces")


class Tracer(BaseCallbackHandler):
    def __init__(self) -> None:
        self.steps: list[dict[str, Any]] = []
        self._open: dict[UUID, tuple[float, str, str]] = {}
        self.started = datetime.now().isoformat(timespec="seconds")

    # -- model calls -------------------------------------------------------
    def on_chat_model_start(self, serialized, messages, *, run_id: UUID, metadata=None, **kwargs) -> None:
        node = (metadata or {}).get("langgraph_node", "?")
        model = (metadata or {}).get("ls_model_name") or (serialized or {}).get("name", "?")
        self._open[run_id] = (time.perf_counter(), node, model)

    def on_llm_end(self, response, *, run_id: UUID, **kwargs) -> None:
        start, node, model = self._open.pop(run_id, (time.perf_counter(), "?", "?"))
        usage = _usage(response)
        self.steps.append({
            "kind": "model", "node": node, "model": model,
            "latency_ms": round((time.perf_counter() - start) * 1000),
            "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
        })

    def on_llm_error(self, error, *, run_id: UUID, **kwargs) -> None:
        start, node, model = self._open.pop(run_id, (time.perf_counter(), "?", "?"))
        self.steps.append({
            "kind": "model", "node": node, "model": model,
            "latency_ms": round((time.perf_counter() - start) * 1000), "error": f"{type(error).__name__}: {error}",
        })

    # -- rule engine ---------------------------------------------------------
    def tool_call(self, name: str, latency_ms: float, **fields: Any) -> None:
        self.steps.append({"kind": "tool", "node": "match", "tool": name, "latency_ms": round(latency_ms), **fields})

    # -- output --------------------------------------------------------------
    def totals(self) -> dict[str, Any]:
        return {
            "steps": len(self.steps),
            "model_calls": sum(1 for s in self.steps if s["kind"] == "model"),
            "input_tokens": sum(s.get("input_tokens") or 0 for s in self.steps),
            "output_tokens": sum(s.get("output_tokens") or 0 for s in self.steps),
            "latency_ms": sum(s.get("latency_ms") or 0 for s in self.steps),
        }

    def summary(self) -> str:
        lines = []
        for i, s in enumerate(self.steps, 1):
            if s["kind"] == "model":
                toks = f"{s.get('input_tokens') or '?'} in / {s.get('output_tokens') or '?'} out"
                err = f" ERROR {s['error']}" if "error" in s else ""
                lines.append(f"{i}. model  {s['node']:<8} {s['model']}  {s['latency_ms']} ms  {toks}{err}")
            else:
                extra = " ".join(f"{k}={v}" for k, v in s.items() if k not in {"kind", "node", "tool", "latency_ms"})
                lines.append(f"{i}. tool   {s['node']:<8} {s['tool']}  {s['latency_ms']} ms  {extra}")
        t = self.totals()
        lines.append(f"total: {t['model_calls']} model calls, {t['input_tokens']} in / {t['output_tokens']} out tokens, {t['latency_ms']} ms")
        return "\n".join(lines)

    def write(self, directory: Optional[Path] = None) -> Path:
        directory = directory or TRACE_DIR
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.started.replace(':', '-')}.jsonl"
        with path.open("a", encoding="utf-8") as f:
            for s in self.steps:
                f.write(json.dumps({"run_started": self.started, **s}) + "\n")
            f.write(json.dumps({"run_started": self.started, "kind": "total", **self.totals()}) + "\n")
        return path


def _usage(response) -> dict[str, Any]:
    """Token usage from an LLMResult, across providers."""
    for gens in getattr(response, "generations", []) or []:
        for g in gens:
            msg = getattr(g, "message", None)
            meta = getattr(msg, "usage_metadata", None)
            if meta:
                return dict(meta)
    out = getattr(response, "llm_output", None) or {}
    usage = out.get("usage") or out.get("token_usage") or {}
    return {
        "input_tokens": usage.get("input_tokens") or usage.get("prompt_tokens"),
        "output_tokens": usage.get("output_tokens") or usage.get("completion_tokens"),
    }
