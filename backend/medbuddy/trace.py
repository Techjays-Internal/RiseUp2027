"""Step-by-step run traces: one JSONL file per run in traces/.

Every line is one event: run_start, model_call, tool_call, final_answer, run_end.
Model calls carry tokens and latency; tool calls carry arguments, result and latency.
"""
import json
import time
import uuid
from datetime import datetime, timezone

from langchain_core.callbacks import BaseCallbackHandler

from .config import PRICE_IN_PER_1M, PRICE_OUT_PER_1M, TRACES_DIR


class Tracer:
    def __init__(self, run_id=None):
        self.run_id = run_id or uuid.uuid4().hex[:12]
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        TRACES_DIR.mkdir(parents=True, exist_ok=True)
        self.path = TRACES_DIR / f"{stamp}_{self.run_id}.jsonl"
        self.records = []
        self._start = time.perf_counter()

    def log(self, kind, **fields):
        record = {"step": len(self.records) + 1, "kind": kind,
                  "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **fields}
        self.records.append(record)
        with self.path.open("a") as f:
            f.write(json.dumps(record, default=str) + "\n")
        return record

    def summary(self):
        models = [r for r in self.records if r["kind"] == "model_call"]
        tokens_in = sum(r.get("input_tokens") or 0 for r in models)
        tokens_out = sum(r.get("output_tokens") or 0 for r in models)
        return {
            "model_calls": len(models),
            "tool_calls": sum(r["kind"] == "tool_call" for r in self.records),
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "cost_usd": round((tokens_in * PRICE_IN_PER_1M + tokens_out * PRICE_OUT_PER_1M) / 1e6, 6),
            "latency_ms": round((time.perf_counter() - self._start) * 1000),
        }

    def close(self, **extra):
        summary = self.summary()
        self.log("run_end", **summary, **extra)
        return summary

    def tools_called(self):
        return [r["tool"] for r in self.records if r["kind"] == "tool_call"]


class TraceCallback(BaseCallbackHandler):
    """Feeds LangChain/LangGraph model and tool events into a Tracer."""

    def __init__(self, tracer):
        self.tracer = tracer
        self._open = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self._open[run_id] = (time.perf_counter(), len(messages[0]) if messages else 0)

    def on_llm_end(self, response, *, run_id, **kwargs):
        started, n_messages = self._open.pop(run_id, (time.perf_counter(), 0))
        message = response.generations[0][0].message
        usage = getattr(message, "usage_metadata", None) or {}
        self.tracer.log(
            "model_call",
            model=message.response_metadata.get("model_name"),
            input_messages=n_messages,
            input_tokens=usage.get("input_tokens"),
            output_tokens=usage.get("output_tokens"),
            latency_ms=round((time.perf_counter() - started) * 1000),
            tool_calls=[{"name": c["name"], "args": c["args"]} for c in message.tool_calls],
            text=str(message.content)[:500],
        )

    def on_llm_error(self, error, *, run_id, **kwargs):
        started, _ = self._open.pop(run_id, (time.perf_counter(), 0))
        self.tracer.log("model_error", error=repr(error)[:500],
                        latency_ms=round((time.perf_counter() - started) * 1000))

    def on_tool_start(self, serialized, input_str, *, run_id, inputs=None, **kwargs):
        name = (serialized or {}).get("name") or kwargs.get("name")
        self._open[run_id] = (time.perf_counter(), name, inputs if inputs is not None else input_str)

    def on_tool_end(self, output, *, run_id, **kwargs):
        started, name, args = self._open.pop(run_id, (time.perf_counter(), None, None))
        content = getattr(output, "content", output)
        try:
            result = json.loads(content)
        except (TypeError, ValueError):
            result = content
        self.tracer.log("tool_call", tool=name, args=args, result=result,
                        latency_ms=round((time.perf_counter() - started) * 1000))

    def on_tool_error(self, error, *, run_id, **kwargs):
        started, name, args = self._open.pop(run_id, (time.perf_counter(), None, None))
        self.tracer.log("tool_call", tool=name, args=args, error=repr(error)[:500],
                        latency_ms=round((time.perf_counter() - started) * 1000))
