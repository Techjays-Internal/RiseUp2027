"""Step-by-step run traces: runs/<run_id>.jsonl (docs/DESIGN.md §9)."""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .scene import ROOT

RUNS_DIR = ROOT / "runs"
MAX_FIELD_CHARS = 4000

# ---------------------------------------------------------------- token prices (USD per million tokens)
# Anthropic first-party list prices (input, output), matched by the longest model-id prefix. Cache read/write
# discounts are ignored: the gateway reports plain input/output tokens, so this is an upper bound for cached runs.
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.00, 40.00),
    "claude-fable-5": (10.00, 50.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-opus-4": (5.00, 25.00),
    "claude-sonnet-5": (2.00, 10.00),   # Sonnet 5 and 5.5
    "claude-sonnet-4": (3.00, 15.00),
    "claude-haiku-5": (0.10, 0.50),
    "claude-haiku-4": (1.00, 5.00),
    "oracle": (0.0, 0.0),               # evals --mode oracle: no LLM, no cost
}
# A model id that matches no prefix (e.g. plain "claude" through the local gateway) is priced as a Sonnet-class
# model and every cost computed from it is flagged estimated.
DEFAULT_PRICE_PER_MTOK: tuple[float, float] = (3.00, 15.00)


def price_for(model: str | None) -> tuple[float, float, bool]:
    """(input_usd_per_mtok, output_usd_per_mtok, estimated) for a model id. Longest matching prefix wins."""
    name = (model or "").strip().lower().rsplit("/", 1)[-1]
    for prefix in sorted(PRICES_PER_MTOK, key=len, reverse=True):
        if name.startswith(prefix):
            return (*PRICES_PER_MTOK[prefix], False)
    return (*DEFAULT_PRICE_PER_MTOK, True)


def is_estimated(model: str | None) -> bool:
    """True when the model has no known price and cost_usd falls back to the Sonnet-class estimate."""
    return price_for(model)[2]


def cost_usd(model: str | None, input_tokens: int | None, output_tokens: int | None) -> float:
    """Dollar cost of one call (or a run total) from token counts. Unknown model: Sonnet-class estimate ($3/$15)."""
    p_in, p_out, _ = price_for(model)
    return round(((input_tokens or 0) * p_in + (output_tokens or 0) * p_out) / 1_000_000, 8)


def new_run_id(scene_id: str, mode: str) -> str:
    return f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{scene_id}-{mode}-{uuid.uuid4().hex[:6]}"


def _clip(v):
    s = json.dumps(v, default=str)
    if len(s) <= MAX_FIELD_CHARS:
        return v
    return {"_truncated": True, "preview": s[:MAX_FIELD_CHARS]}


class Tracer:
    def __init__(self, run_id: str, scene_id: str, mode: str, request: str, model: str,
                 echo: bool = True, runs_dir: Path | None = None):
        self.run_id, self.echo, self.model = run_id, echo, model
        self.cost_estimated = is_estimated(model)
        self.cost = 0.0
        self.dir = runs_dir or RUNS_DIR
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / f"{run_id}.jsonl"
        self.t0 = time.perf_counter()
        self.model_calls = self.tool_calls = self.input_tokens = self.output_tokens = 0
        self._write({"type": "run_start", "run_id": run_id, "scene": scene_id, "mode": mode, "request": request,
                     "model": model, "t": datetime.now(timezone.utc).isoformat()})
        self._say(f"▶ run {run_id} · scene {scene_id} · {mode} · model {model}")

    def _write(self, obj: dict) -> None:
        with self.path.open("a") as f:
            f.write(json.dumps(obj, default=str) + "\n")

    def _say(self, line: str) -> None:
        if self.echo:
            print(line, flush=True)

    def model_call(self, step: int, latency_ms: int, input_tokens: int | None, output_tokens: int | None,
                   tool_calls: list[str], text: str = "") -> None:
        self.model_calls += 1
        self.input_tokens += input_tokens or 0
        self.output_tokens += output_tokens or 0
        cost = cost_usd(self.model, input_tokens, output_tokens)
        self.cost += cost
        self._write({"type": "model_call", "step": step, "latency_ms": latency_ms, "input_tokens": input_tokens,
                     "output_tokens": output_tokens, "cost_usd": cost, "cost_estimated": self.cost_estimated,
                     "tool_calls": tool_calls, "text": (text or "")[:MAX_FIELD_CHARS]})
        self._say(f"  [{step}] model {latency_ms} ms · tokens in {input_tokens} out {output_tokens} · ${cost:.4f} · "
                  f"{'calls ' + ', '.join(tool_calls) if tool_calls else 'no tool call'}")

    def tool_call(self, step: int, name: str, args, result: dict, latency_ms: int) -> None:
        self.tool_calls += 1
        ok = "error" not in result
        self._write({"type": "tool_call", "step": step, "name": name, "args": _clip(args), "result": _clip(result),
                     "latency_ms": latency_ms, "ok": ok})
        brief = result.get("summary") or result.get("error") or result.get("note") or ""
        if isinstance(brief, dict):  # structured tool error {"code", "message", "hint"}
            brief = f"{brief.get('code', '')}: {brief.get('message', '')}"
        brief = str(brief)
        self._say(f"      ↳ {name} {'ok' if ok else 'ERROR'} ({latency_ms} ms) {brief[:160]}")

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def cost_usd(self) -> float:
        """Running cost of the model calls so far (the harness cost cap reads this)."""
        return round(self.cost, 8)

    def end(self, verdict: str | None, stopped_reason: str, steps: int, error: str | None = None) -> dict:
        summary = {"type": "run_end", "verdict": verdict, "stopped_reason": stopped_reason, "steps": steps,
                   "model_calls": self.model_calls, "tool_calls": self.tool_calls,
                   "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                   "total_tokens": self.total_tokens, "cost_usd": self.cost_usd,
                   "cost_estimated": self.cost_estimated and self.total_tokens > 0,
                   "latency_ms": int((time.perf_counter() - self.t0) * 1000), "error": error}
        self._write(summary)
        est = " (est.)" if summary["cost_estimated"] else ""
        self._say(f"■ {stopped_reason} · verdict {verdict} · {steps} steps · tokens {self.input_tokens}/{self.output_tokens}"
                  f" · ${summary['cost_usd']:.4f}{est} · {summary['latency_ms']} ms · trace {self.path}")
        return summary
