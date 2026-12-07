"""
trace.py: records every step of an agent run (playbook requirement).

WHAT A TRACE IS
    A step-by-step diary of one question:
      - each model call: how long it took, tokens used, what Claude decided
      - each tool call: which tool, with what input, what came back, how long it took
      - the final answer and the totals
      - (Week 2) the estimated cost of every model call and of the whole run (see pricing.py)
    It's saved as one JSON object per line in traces/<time>_<id>.jsonl, so it can be
    read by people (debugging, demos) and by code (Week 2 cost stats, Week 3 trajectory evals).

USE
    t = Trace(question)
    t.log("model_call", step=1, latency_s=3.2, ...)
    t.finish(answer)
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from pathlib import Path

from pricing import cost_usd

TRACE_DIR = Path(__file__).resolve().parent.parent / "traces"


class Trace:
    def __init__(self, question: str, model: str = ""):
        TRACE_DIR.mkdir(exist_ok=True)
        self.run_id = uuid.uuid4().hex[:8]
        self.path = TRACE_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{self.run_id}.jsonl"
        self.start = time.perf_counter()
        self.model = model
        self.tokens = 0
        self.cost = 0.0                       # estimated US$ for the whole run
        self.model_calls = 0
        self.tool_calls = 0
        self.log("run_start", question=question, model=model)

    def log(self, event: str, **data) -> None:
        """Append one event (one line) to the trace file."""
        if event == "model_call":
            self.model_calls += 1
            usage = data.get("usage", {}) or {}
            self.tokens += usage.get("total_tokens", 0) or 0
            # price this step: input (prompt) and output (completion) tokens are priced differently
            data.setdefault("cost_usd", cost_usd(self.model, usage.get("prompt_tokens"),
                                                 usage.get("completion_tokens")))
            self.cost += data["cost_usd"]
        if event == "tool_call":
            self.tool_calls += 1
        record = {"run_id": self.run_id, "event": event,
                  "t_s": round(time.perf_counter() - self.start, 2), **data}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")

    def finish(self, answer: str, status: str = "ok") -> dict:
        summary = {"status": status, "answer": answer,
                   "model_calls": self.model_calls, "tool_calls": self.tool_calls,
                   "total_tokens": self.tokens,
                   "total_cost_usd": round(self.cost, 6),
                   "total_latency_s": round(time.perf_counter() - self.start, 2),
                   "trace_file": str(self.path)}
        self.log("run_end", **summary)
        return summary
