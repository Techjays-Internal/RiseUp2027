"""Run trace: one entry per model call and per tool call, with latency, tokens and cost, plus harness notes
(context compaction, loop detection, budget stops, suspicious tool output)."""

import json
import time

from .. import config


def _short(value, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def cost_usd(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens * config.LLM_PRICE_INPUT_PER_M + output_tokens * config.LLM_PRICE_OUTPUT_PER_M) / 1_000_000


class Trace:
    def __init__(self, engine: str) -> None:
        self.engine = engine
        self.steps: list[dict] = []
        self._t0 = time.perf_counter()

    def model(self, *, name: str, latency_ms: float, input_tokens: int = 0, output_tokens: int = 0,
              tool_calls: list[str] | None = None, text: str | None = None) -> None:
        i, o = int(input_tokens or 0), int(output_tokens or 0)
        self.steps.append({
            "n": len(self.steps) + 1, "kind": "model", "name": name, "latency_ms": round(latency_ms),
            "input_tokens": i, "output_tokens": o, "cost_usd": round(cost_usd(i, o), 6),
            "tool_calls": tool_calls or [], "text": _short(text) if text else None,
        })

    def tool(self, *, name: str, args: dict, result: dict, latency_ms: float, attempts: int = 1) -> None:
        self.steps.append({
            "n": len(self.steps) + 1, "kind": "tool", "name": name, "latency_ms": round(latency_ms),
            "ok": "error" not in result, "attempts": attempts, "args": args, "result": _short(result, 300),
        })

    def note(self, kind: str, message: str) -> None:
        """Harness events: compaction, loop, budget, injection, retry."""
        self.steps.append({"n": len(self.steps) + 1, "kind": "note", "name": kind, "message": message, "latency_ms": 0})

    def cost(self) -> float:
        return sum(s.get("cost_usd", 0) for s in self.steps if s["kind"] == "model")

    def totals(self) -> dict:
        models = [s for s in self.steps if s["kind"] == "model"]
        tools = [s for s in self.steps if s["kind"] == "tool"]
        return {
            "model_calls": len(models),
            "tool_calls": len(tools),
            "tool_errors": sum(1 for s in tools if not s["ok"]),
            "input_tokens": sum(s["input_tokens"] for s in models),
            "output_tokens": sum(s["output_tokens"] for s in models),
            "cost_usd": round(self.cost(), 6),
            "model_ms": sum(s["latency_ms"] for s in models),
            "wall_ms": round((time.perf_counter() - self._t0) * 1000),
            "notes": [s["name"] for s in self.steps if s["kind"] == "note"],
        }

    def to_dict(self) -> dict:
        return {"engine": self.engine, "steps": self.steps, "totals": self.totals(),
                "pricing_per_m": {"input": config.LLM_PRICE_INPUT_PER_M, "output": config.LLM_PRICE_OUTPUT_PER_M}}


def render(trace: dict) -> str:
    rows = [f"TRACE  engine={trace['engine']}"]
    for s in trace["steps"]:
        if s["kind"] == "model":
            calls = ", ".join(s["tool_calls"]) or (f'text: {s["text"]}' if s.get("text") else "-")
            rows.append(f"  {s['n']:>2}. model {s['name']:<18} {s['latency_ms']:>6} ms  "
                        f"tok {s['input_tokens']:>5}/{s['output_tokens']:<4} ${s.get('cost_usd', 0):.5f} -> {calls}")
        elif s["kind"] == "tool":
            mark = "ok " if s["ok"] else "ERR"
            tries = f" x{s['attempts']}" if s.get("attempts", 1) > 1 else ""
            rows.append(f"  {s['n']:>2}. tool  {s['name']:<18} {s['latency_ms']:>6} ms  {mark}{tries} "
                        f"{_short(s['args'], 70)} => {_short(s['result'], 110)}")
        else:
            rows.append(f"  {s['n']:>2}. note  {s['name']:<18} {s['message']}")
    t = trace["totals"]
    rows.append(f"  total: {t['model_calls']} model calls, {t['tool_calls']} tool calls ({t['tool_errors']} errors), "
                f"{t['input_tokens']} in / {t['output_tokens']} out tokens, ${t['cost_usd']:.4f}, {t['wall_ms']} ms")
    return "\n".join(rows)
