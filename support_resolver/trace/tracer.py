"""Step-by-step run trace: one JSON line per event in runs/<run_id>.jsonl.

Event types: run_start, model_call, tool_call, run_end.
"""

import json
import threading
from datetime import UTC, datetime
from pathlib import Path

from support_resolver.trace.pricing import cost_usd


class Tracer:
    def __init__(self, run_id: str, runs_dir: Path | str, model: str = ""):
        self.run_id = run_id
        self.model = model
        self.path = Path(runs_dir) / f"{run_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.tool_names: list[str] = []
        self.flags: set[str] = set()  # once-per-run markers, e.g. cost_cap_unavailable
        self._totals = {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0,
                        "model_calls": 0, "tool_calls": 0, "latency_ms": 0}
        self._lock = threading.Lock()  # LangGraph fires tool events from worker threads

    def event(self, type: str, **fields) -> None:
        with self._lock:
            if type == "model_call":
                pt, ct = fields.get("prompt_tokens") or 0, fields.get("completion_tokens") or 0
                fields.setdefault("cost_usd", cost_usd(self.model, pt, ct))
                self._totals["prompt_tokens"] += pt
                self._totals["completion_tokens"] += ct
                self._totals["model_calls"] += 1
                if fields["cost_usd"] is not None and self._totals["cost_usd"] is not None:
                    self._totals["cost_usd"] += fields["cost_usd"]
                else:
                    self._totals["cost_usd"] = None
            if type == "tool_call":
                self._totals["tool_calls"] += 1
                self.tool_names.append(fields.get("name"))
            if type in ("model_call", "tool_call"):
                self._totals["latency_ms"] += fields.get("latency_ms") or 0
            line = {"ts": datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="milliseconds"), "type": type, **fields}
            with self.path.open("a") as f:
                f.write(json.dumps(line, default=str) + "\n")

    def totals(self) -> dict:
        with self._lock:
            t = dict(self._totals)
        if t["cost_usd"] is not None:
            t["cost_usd"] = round(t["cost_usd"], 6)
        return t
