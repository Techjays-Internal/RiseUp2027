"""A step-by-step trace of one agent run: nodes, model calls, tool calls, tokens, latency.

Saved as JSON in traces/. The same events can be streamed to the UI later.
"""

import json
import re
from datetime import datetime

from .config import TRACES_DIR


class Tracer:
    def __init__(self, run_id: str, model: str, on_event=None):
        self.run_id = run_id
        self.model = model
        self.started = datetime.now()
        self.events: list[dict] = []
        self.on_event = on_event  # optional callback, e.g. print live progress

    def add(self, type_: str, **fields) -> None:
        event = {"type": type_, "t": round((datetime.now() - self.started).total_seconds(), 2),
                 **fields}
        self.events.append(event)
        if self.on_event:
            self.on_event(event)

    def totals(self) -> dict:
        llm = [e for e in self.events if e["type"] == "llm_call"]
        return {
            "llm_calls": len(llm),
            "tool_calls": sum(1 for e in self.events if e["type"] == "tool_call"),
            "input_tokens": sum(e["input_tokens"] for e in llm),
            "output_tokens": sum(e["output_tokens"] for e in llm),
            "tokens_estimated": any(e["tokens_estimated"] for e in llm),
            "llm_latency_s": round(sum(e["latency_s"] for e in llm), 2),
            "total_latency_s": round((datetime.now() - self.started).total_seconds(), 2),
        }

    def save(self, diagnosis: dict | None = None, error: str | None = None):
        TRACES_DIR.mkdir(exist_ok=True)
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "_", self.run_id)[:40]  # never a path from user input
        path = TRACES_DIR / f"{safe_id}_{self.started:%Y%m%dT%H%M%S%f}.json"
        path.write_text(json.dumps({
            "run_id": self.run_id,
            "model": self.model,
            "started_at": self.started.isoformat(timespec="seconds"),
            "status": "error" if error else "ok",
            "error": error,
            "totals": self.totals(),
            "diagnosis": diagnosis,
            "events": self.events,
        }, indent=2, default=str))
        return path
