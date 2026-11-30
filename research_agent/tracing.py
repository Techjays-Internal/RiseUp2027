"""STEP 5 - Tracing: a step-by-step record of every agent run.

Each run writes ONE file:  traces/<run_id>.jsonl
JSONL = one JSON object per line, one line per event. Easy to append while the run is
still going (nothing is lost if it crashes) and easy to read back with a few lines of Python.

Event types (the "event" field):
  run_start   question, model, limits
  model_call  step, latency, tokens, estimated cost, stop_reason, Claude's text, tools requested
  tool_call   step, tool name, input, full result, error?, latency
  run_end     totals (steps, tokens, cost, time), why it stopped, report path

This module is framework-independent: the raw loop uses it now, and the framework
version will use the same file format so traces can be compared.
"""

import json
import time
import uuid
from datetime import datetime
from pathlib import Path

TRACE_DIR = Path("traces")

# USD per 1M tokens (input, output). Used for an ESTIMATE only - check current pricing.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    if model not in PRICES:
        return None
    price_in, price_out = PRICES[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


class Tracer:
    def __init__(self, question: str, model: str, **settings):
        self.run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
        self.model = model
        TRACE_DIR.mkdir(exist_ok=True)
        self.path = TRACE_DIR / f"{self.run_id}.jsonl"
        self._start = time.perf_counter()
        # running totals
        self.steps = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.tool_calls = 0
        self.tool_errors = 0
        self._write("run_start", question=question, model=model, settings=settings)

    def _write(self, event: str, **data) -> None:
        record = {"event": event, "run_id": self.run_id, "ts": datetime.now().isoformat(timespec="milliseconds"), **data}
        with self.path.open("a", encoding="utf-8") as f:  # append one line per event
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def model_call(self, step: int, latency_s: float, usage, stop_reason: str, text: str, tool_requests: list[dict]) -> None:
        self.steps = step
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        self._write(
            "model_call",
            step=step,
            latency_s=round(latency_s, 3),
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", None) or 0,
            cost_usd=estimate_cost(self.model, usage.input_tokens, usage.output_tokens),
            stop_reason=stop_reason,
            text=text,
            tool_requests=tool_requests,
        )

    def tool_call(self, step: int, name: str, tool_input: dict, result: dict, latency_s: float) -> None:
        self.tool_calls += 1
        is_error = "error" in result
        self.tool_errors += is_error
        self._write(
            "tool_call",
            step=step,
            tool=name,
            input=tool_input,
            result=result,
            is_error=is_error,
            latency_s=round(latency_s, 3),
        )

    def run_end(self, stop_reason: str, report_path: str | None, pages_read: int) -> dict:
        summary = {
            "stop_reason": stop_reason,
            "report_path": report_path,
            "steps": self.steps,
            "tool_calls": self.tool_calls,
            "tool_errors": self.tool_errors,
            "pages_read": pages_read,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": estimate_cost(self.model, self.input_tokens, self.output_tokens),
            "total_latency_s": round(time.perf_counter() - self._start, 3),
        }
        self._write("run_end", **summary)
        return summary


def load_trace(path: str | Path) -> list[dict]:
    """Read a trace file back into a list of events (used by show_trace and the evals)."""
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
