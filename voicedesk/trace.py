"""Step-by-step trace of every call, written as one JSON file per call.

Each event has a type and a time offset in milliseconds from call start. Event types:
  call_start, caller_turn, keypad, model_turn, tool_call, guard, call_end
model_turn events carry tokens and latency; tool_call events carry arguments, result,
status and duration. The summary at the top adds totals and an estimated cost.
"""
from __future__ import annotations

import json
import statistics
import time
from pathlib import Path


class Tracer:
    def __init__(self, trace_dir: Path, call_id: str, meta: dict, prices: tuple[float, float]):
        self.path = trace_dir / call_id[:8] / f"{call_id}.json"
        self.meta = meta
        self.prices = prices
        self.t0 = time.perf_counter()
        self.events: list[dict] = []
        self.listeners: list = []

    def event(self, type_: str, **data) -> dict:
        ev = {"t_ms": round((time.perf_counter() - self.t0) * 1000), "type": type_, **data}
        self.events.append(ev)
        for listener in self.listeners:
            listener(ev)
        return ev

    def live(self, type_: str, **data) -> None:
        """Send an event to live listeners (the browser page) without writing it to the trace
        file. Used for the agent's words as they are spoken; the full turn is traced once it ends."""
        ev = {"t_ms": round((time.perf_counter() - self.t0) * 1000), "type": type_, **data}
        for listener in self.listeners:
            listener(ev)

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return round(tokens_in / 1e6 * self.prices[0] + tokens_out / 1e6 * self.prices[1], 6)

    def summary(self) -> dict:
        turns = [e for e in self.events if e["type"] == "model_turn"]
        tools = [e for e in self.events if e["type"] == "tool_call"]
        tin = sum(e.get("tokens_in", 0) for e in turns)
        tout = sum(e.get("tokens_out", 0) for e in turns)
        first = [e["first_output_ms"] for e in turns if e.get("first_output_ms") is not None]
        return {
            "model_turns": len(turns),
            "tool_calls": len(tools),
            "tool_errors": sum(1 for e in tools if e.get("status") != "ok"),
            "guards_triggered": sum(1 for e in self.events if e["type"] == "guard"),
            "tokens_in": tin,
            "tokens_out": tout,
            "cost_usd_estimate": self.cost(tin, tout),
            "cost_breakdown_usd": {"input": self.cost(tin, 0), "output": self.cost(0, tout),
                                   "first_turn_input_tokens": turns[0].get("tokens_in", 0) if turns else 0,
                                   "last_turn_input_tokens": turns[-1].get("tokens_in", 0) if turns else 0},
            "tool_retries": sum(1 for e in self.events if e["type"] == "tool_retry"),
            "first_output_ms_median": round(statistics.median(first)) if first else None,
            "first_output_ms_max": max(first) if first else None,
            "duration_ms": self.events[-1]["t_ms"] if self.events else 0,
        }

    def save(self, outcome: dict | None = None) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        doc = {"meta": self.meta, "summary": self.summary(), "outcome": outcome, "events": self.events}
        self.path.write_text(json.dumps(doc, ensure_ascii=False, indent=2))
        return self.path
