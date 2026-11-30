"""Step-by-step trace of one agent run: every model call and tool call, with tokens,
latency and an estimated cost. Written to traces/<run_id>.json after each run."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

TRACE_DIR = Path(__file__).resolve().parent.parent / "traces"

# USD per 1M tokens (input, output), Anthropic first-party list prices.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


@dataclass
class Trace:
    question: str
    engine: str
    model: str
    run_id: str = field(default_factory=lambda: time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6])
    steps: list[dict] = field(default_factory=list)
    answer: str | None = None
    stopped_by: str | None = None
    _started: float = field(default_factory=time.perf_counter, repr=False)

    def model_call(self, response, latency_ms: float) -> None:
        usage = response.usage
        self.steps.append({
            "step": len(self.steps) + 1,
            "type": "model_call",
            "model": response.model,
            "stop_reason": response.stop_reason,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "latency_ms": round(latency_ms, 1),
            "text": "".join(b.text for b in response.content if b.type == "text")[:2000],
            "tool_calls": [{"name": b.name, "input": b.input} for b in response.content if b.type == "tool_use"],
        })

    def tool_call(self, name: str, args: dict, result: str, is_error: bool, latency_ms: float) -> None:
        self.steps.append({
            "step": len(self.steps) + 1,
            "type": "tool_call",
            "tool": name,
            "input": args,
            "is_error": is_error,
            "result": result[:2000],
            "latency_ms": round(latency_ms, 2),
        })

    def totals(self) -> dict:
        calls = [s for s in self.steps if s["type"] == "model_call"]
        tin = sum(s["input_tokens"] for s in calls)
        tout = sum(s["output_tokens"] for s in calls)
        pin, pout = PRICES.get(self.model, (0.0, 0.0))
        return {
            "model_calls": len(calls),
            "tool_calls": sum(1 for s in self.steps if s["type"] == "tool_call"),
            "input_tokens": tin,
            "output_tokens": tout,
            "est_cost_usd": round(tin / 1e6 * pin + tout / 1e6 * pout, 5),
            "latency_ms": round((time.perf_counter() - self._started) * 1000, 1),
        }

    def save(self) -> Path:
        TRACE_DIR.mkdir(exist_ok=True)
        path = TRACE_DIR / f"{self.run_id}.json"
        data = {k: v for k, v in asdict(self).items() if not k.startswith("_")}
        data["totals"] = self.totals()
        path.write_text(json.dumps(data, indent=2, default=str))
        return path

    def print_summary(self) -> None:
        for s in self.steps:
            if s["type"] == "model_call":
                calls = ", ".join(c["name"] for c in s["tool_calls"]) or "-"
                print(f"  [{s['step']:>2}] model  {s['stop_reason']:<9} in={s['input_tokens']:<6} "
                      f"out={s['output_tokens']:<5} {s['latency_ms']:>7.0f} ms  tools: {calls}")
            else:
                flag = "ERROR " if s["is_error"] else ""
                print(f"  [{s['step']:>2}] tool   {s['tool']:<15} {s['latency_ms']:>7.1f} ms  {flag}"
                      f"{json.dumps(s['input'])[:90]}")
        print(f"  totals: {self.totals()}")
