"""Step-by-step run trace: every model call and tool call, with tokens and latency.

Each run writes one JSONL file to traces/ (one event per line) and can print
the same events live to the terminal.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

from . import config


class Trace:
    def __init__(self, label: str, impl: str, verbose: bool = True):
        self.run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{label}-{impl}-{uuid.uuid4().hex[:6]}"
        self.impl = impl
        self.verbose = verbose
        self.events: list[dict] = []
        self.step = 0
        self.path = Path(config.TRACE_DIR) / f"{self.run_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _emit(self, event: dict) -> None:
        event = {"run_id": self.run_id, "impl": self.impl, "ts": round(time.time(), 3), **event}
        self.events.append(event)
        with self.path.open("a") as f:
            f.write(json.dumps(event, default=str) + "\n")
        if self.verbose:
            print(_fmt(event))

    def borrower(self, text: str) -> None:
        self._emit({"type": "borrower", "text": text})

    def agent(self, text: str) -> None:
        self._emit({"type": "agent", "text": text})

    def model_call(self, latency_ms: float, prompt_tokens: int | None, completion_tokens: int | None,
                   tool_calls: list[dict], text: str | None, cost_usd: float | None = None,
                   model: str | None = None, endpoint: str = "primary") -> None:
        self.step += 1
        self._emit({"type": "model_call", "step": self.step, "model": model or config.MODEL, "endpoint": endpoint,
                    "latency_ms": round(latency_ms), "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens, "cost_usd": cost_usd,
                    "tool_calls": tool_calls, "text": text})

    def tool_call(self, name: str, args: dict, result: dict, latency_ms: float, guard: str | None = None) -> None:
        ev = {"type": "tool_call", "step": self.step, "tool": name, "args": args,
              "ok": bool(result.get("ok")), "result": result, "latency_ms": round(latency_ms, 1)}
        if guard:
            ev["guard"] = guard
        self._emit(ev)

    def guard(self, kind: str, detail: str) -> None:
        """The harness stepped in: retry, blocked call, budget stop, context trim, injection removed, ..."""
        self._emit({"type": "guard", "step": self.step, "kind": kind, "detail": detail})

    def note(self, text: str) -> None:
        self._emit({"type": "note", "text": text})

    def totals(self) -> dict:
        calls = [e for e in self.events if e["type"] == "model_call"]
        return {
            "model_calls": len(calls),
            "tool_calls": sum(e["type"] == "tool_call" for e in self.events),
            "prompt_tokens": sum(e["prompt_tokens"] or 0 for e in calls),
            "completion_tokens": sum(e["completion_tokens"] or 0 for e in calls),
            "model_latency_ms": sum(e["latency_ms"] for e in calls),
            "cost_usd": round(sum(e.get("cost_usd") or 0 for e in calls), 5),
            "guards": _count(e["kind"] for e in self.events if e["type"] == "guard"),
        }

    def finish(self, outcome: dict) -> dict:
        totals = self.totals()
        self._emit({"type": "summary", **totals, "outcome": outcome})
        return totals


def _count(items) -> dict:
    out: dict[str, int] = {}
    for i in items:
        out[i] = out.get(i, 0) + 1
    return out


def _fmt(e: dict) -> str:
    t = e["type"]
    if t == "borrower":
        return f"\n  BORROWER > {e['text']}"
    if t == "agent":
        return f"  RECOVA   > {e['text']}"
    if t == "model_call":
        calls = ", ".join(c["name"] for c in e["tool_calls"]) or "-"
        cost = f"  ${e['cost_usd']:.4f}" if e.get("cost_usd") is not None else ""
        return (f"    [step {e['step']}] model {e['latency_ms']}ms  in={e['prompt_tokens']} out={e['completion_tokens']}"
                f"{cost}  tools: {calls}")
    if t == "tool_call":
        res = e["result"]
        brief = "ok" if res.get("ok") else f"{e.get('guard') or 'refused'}: {res.get('error')}"
        return f"      -> {e['tool']}({json.dumps(e['args'])}) {brief}"
    if t == "guard":
        return f"      !! guard {e['kind']}: {e['detail']}"
    if t == "summary":
        return (f"\n  == {e['model_calls']} model calls, {e['tool_calls']} tool calls, "
                f"{e['prompt_tokens']}+{e['completion_tokens']} tokens, ${e.get('cost_usd', 0):.4f}, "
                f"{e['model_latency_ms'] / 1000:.1f}s model time, guards {e.get('guards') or {}}"
                f"\n  == disposition: {e['outcome'].get('disposition')}   trace: {config.TRACE_DIR}/{e['run_id']}.jsonl")
    return f"  ({e.get('text')})"
