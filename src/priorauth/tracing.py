"""Step-level JSONL trace: one line per model call, tool call, node and result.

Every run writes traces/<run_id>.jsonl. The tracer is looked up by run_id (not kept in graph
state) so the state stays JSON-serialisable for the checkpointer, and a resumed run keeps
appending to the same file.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import TRACES_DIR


class Tracer:
    def __init__(self, run_id: str, path: Path):
        self.run_id = run_id
        self.path = path
        self._lock = threading.Lock()
        self.step = 0
        self.tokens_in = 0
        self.tokens_out = 0
        self.cost_usd = 0.0
        self.cost_known = True  # false once any model call had no price
        self.started = time.time()
        if path.exists():  # resuming: continue numbering and totals
            for line in path.read_text().splitlines():
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                self.step = max(self.step, rec.get("step", 0))
                if rec.get("type") == "model_call":
                    self.tokens_in += rec.get("tokens_in", 0) or 0
                    self.tokens_out += rec.get("tokens_out", 0) or 0
                    self._add_cost(rec)
                if rec.get("type") == "run_start":
                    self.started = datetime.fromisoformat(rec["ts"]).timestamp()

    def _add_cost(self, rec: dict[str, Any]) -> None:
        if rec.get("error"):
            return
        if rec.get("cost_usd") is None:
            self.cost_known = False
        else:
            self.cost_usd += rec["cost_usd"]

    def log(self, type_: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            self.step += 1
            if type_ == "model_call":
                self.tokens_in += fields.get("tokens_in", 0) or 0
                self.tokens_out += fields.get("tokens_out", 0) or 0
                self._add_cost(fields)
            rec = {"run_id": self.run_id, "step": self.step, "type": type_,
                   "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **fields}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps(rec, default=str) + "\n")
            return rec

    def totals(self) -> dict[str, Any]:
        return {"tokens_in": self.tokens_in, "tokens_out": self.tokens_out,
                "cost_usd": round(self.cost_usd, 6) if self.cost_known else None,
                "elapsed_ms": int((time.time() - self.started) * 1000)}


_TRACERS: dict[str, Tracer] = {}
_REG_LOCK = threading.Lock()


def get_tracer(run_id: str) -> Tracer:
    with _REG_LOCK:
        if run_id not in _TRACERS:
            _TRACERS[run_id] = Tracer(run_id, TRACES_DIR / f"{run_id}.jsonl")
        return _TRACERS[run_id]


def read_trace(run_id: str) -> list[dict[str, Any]]:
    path = TRACES_DIR / f"{run_id}.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def preview(value: Any, limit: int = 240) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[: limit - 1] + "…"
