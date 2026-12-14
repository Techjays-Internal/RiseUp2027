"""Step-by-step run trace: every model call and tool call, with tokens and latency.

Written as JSONL (one event per line) so it can be read with jq and graded later.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .harness import cost_usd


class Trace:
    def __init__(self, path: Path | None = None, echo: bool = False):
        self.events: list[dict] = []
        self.path = path
        self.echo = echo
        self.t0 = time.perf_counter()
        self.model: str | None = None
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")

    def add(self, type_: str, **fields) -> dict:
        event = {"type": type_, "t_ms": round((time.perf_counter() - self.t0) * 1000), **fields}
        if type_ == "start":
            self.model = fields.get("model")
        self.events.append(event)
        if self.path:
            with open(self.path, "a") as f:
                f.write(json.dumps(event) + "\n")
        if self.echo:
            print(_pretty(event))
        return event

    def totals(self) -> dict:
        calls = [e for e in self.events if e["type"] == "model_call"]
        return {
            "model_calls": len(calls),
            "tool_calls": sum(1 for e in self.events if e["type"] == "tool_call"),
            "prompt_tokens": sum(e.get("prompt_tokens") or 0 for e in calls),
            "completion_tokens": sum(e.get("completion_tokens") or 0 for e in calls),
            "model_latency_ms": sum(e["latency_ms"] for e in calls),
            "retries": sum(1 for e in self.events if e["type"] == "retry"),
            "cost_usd": cost_usd([(e.get("model") or self.model, e.get("prompt_tokens") or 0,
                                   e.get("completion_tokens") or 0) for e in calls]),
            "wall_ms": round((time.perf_counter() - self.t0) * 1000),
        }


def _pretty(e: dict) -> str:
    if e["type"] == "model_call":
        calls = ", ".join(e["tool_calls"]) or "(text)"
        return f"[step {e['step']}] model {e['latency_ms']}ms, {e['prompt_tokens']}+{e['completion_tokens']} tok -> {calls}"
    if e["type"] == "retry":
        return f"    retry {e['attempt']} after {e['wait_s']}s: {e['error'][:100]}"
    if e["type"] == "guardrail":
        return f"    GUARDRAIL {e['kind']}: {e['detail'][:120]}"
    if e["type"] == "proposal":
        return f"    PROPOSAL ({e['status']}) {e['action']}({json.dumps(e['args'])}): {e.get('reason', '')[:80]}"
    if e["type"] == "tool_call":
        first = e["result"].splitlines()[0] if e["result"] else ""
        return f"    {e['name']}({e['args']}) {e['latency_ms']}ms: {first[:110]}"
    return f"[{e['type']}] " + json.dumps({k: v for k, v in e.items() if k not in ('type', 't_ms')})[:300]
