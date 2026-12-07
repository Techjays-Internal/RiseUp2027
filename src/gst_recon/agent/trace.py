"""Step-by-step run trace: every model call and tool call, with tokens and latency.

A LangChain callback handler sees each model and tool call as it starts and
ends. Each model call is priced (tokens x the model's price in config), so
the trace shows what every step cost. We write one JSON line per event to
runs/<run_id>.jsonl and print a short line to the console, so every run can
be inspected after the fact.
"""

import json
import time
import uuid
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler

from gst_recon import config


class Tracer(BaseCallbackHandler):
    def __init__(self, model: str, runs_dir: Path = Path("runs"), verbose: bool = True):
        self.model = model
        self.cost_usd = 0.0
        self.run_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        runs_dir.mkdir(exist_ok=True)
        self.path = runs_dir / f"{self.run_id}.jsonl"
        self.verbose = verbose
        self.events: list[dict] = []
        self._started: dict = {}

    def log(self, event: dict) -> None:
        self.events.append(event)
        with open(self.path, "a") as f:
            f.write(json.dumps(event, default=str) + "\n")
        if self.verbose:
            print(f"  [{event['type']}] " + ", ".join(f"{k}={v}" for k, v in event.items() if k != "type"))

    def _elapsed_ms(self, run_id) -> int:
        return round((time.perf_counter() - self._started.pop(run_id, time.perf_counter())) * 1000)

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self._started[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kwargs):
        message = response.generations[0][0].message
        usage = getattr(message, "usage_metadata", None) or {}
        cost = config.cost_usd(self.model, usage.get("input_tokens") or 0, usage.get("output_tokens") or 0)
        self.cost_usd += cost
        self.log(
            {
                "type": "model_call",
                "latency_ms": self._elapsed_ms(run_id),
                "input_tokens": usage.get("input_tokens"),
                "output_tokens": usage.get("output_tokens"),
                "cost_usd": round(cost, 6),
                "tool_calls": [{"name": c["name"], "args": c["args"]} for c in message.tool_calls],
                "text": (message.content or "")[:200] if isinstance(message.content, str) else message.content,
            }
        )

    def on_llm_error(self, error, *, run_id, **kwargs):
        self.log({"type": "model_error", "latency_ms": self._elapsed_ms(run_id), "error": str(error)[:300]})

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self._started[run_id] = (time.perf_counter(), serialized.get("name"), input_str)

    def on_tool_end(self, output, *, run_id, **kwargs):
        start, name, args = self._started.pop(run_id)
        content = getattr(output, "content", output)
        self.log(
            {
                "type": "tool_call",
                "name": name,
                "args": args,
                "latency_ms": round((time.perf_counter() - start) * 1000),
                "result": str(content)[:300],
            }
        )

    def summary(self) -> dict:
        models = [e for e in self.events if e["type"] == "model_call"]
        return {
            "run_id": self.run_id,
            "trace": str(self.path),
            "model_calls": len(models),
            "tool_calls": sum(e["type"] == "tool_call" for e in self.events),
            "input_tokens": sum(e["input_tokens"] or 0 for e in models),
            "output_tokens": sum(e["output_tokens"] or 0 for e in models),
            "model_latency_ms": sum(e["latency_ms"] for e in models),
            "model": self.model,
            "cost_usd": round(self.cost_usd, 6),
        }
