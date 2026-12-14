"""Step-by-step run trace: one JSON line per event in traces/<run_id>.jsonl.

Events: run_start, user_message, model_call, tool_call, agent_reply, error, run_end.
Every model_call has tokens and latency; every tool_call has args, result and latency.
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MAX_TEXT = 2000  # keep trace lines readable


def _clip(value: Any) -> Any:
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + f"... [{len(value) - MAX_TEXT} more chars]"
    return value


class Tracer:
    def __init__(self, trace_dir: Path, mode: str, model: str, *,
                 price_in: float, price_out: float, run_id: str | None = None,
                 meta: dict | None = None):
        self.run_id = run_id or f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
        trace_dir.mkdir(parents=True, exist_ok=True)
        self.path = trace_dir / f"{self.run_id}.jsonl"
        self.events: list[dict] = []
        self.price_in, self.price_out = price_in, price_out
        self.step = 0
        self.started = time.perf_counter()
        self.totals = {"model_calls": 0, "tool_calls": 0, "input_tokens": 0,
                       "output_tokens": 0, "model_latency_ms": 0, "tool_latency_ms": 0}
        self.log("run_start", mode=mode, model=model, **(meta or {}))

    def log(self, event: str, **data: Any) -> dict:
        record = {"run_id": self.run_id, "seq": len(self.events) + 1, "event": event,
                  "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                  **{k: _clip(v) for k, v in data.items()}}
        self.events.append(record)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        return record

    def model_call(self, *, model: str, latency_ms: int, input_tokens: int, output_tokens: int,
                   text: str, tool_calls: list[dict]) -> None:
        self.step += 1
        t = self.totals
        t["model_calls"] += 1
        t["input_tokens"] += input_tokens
        t["output_tokens"] += output_tokens
        t["model_latency_ms"] += latency_ms
        self.log("model_call", step=self.step, model=model, latency_ms=latency_ms,
                 input_tokens=input_tokens, output_tokens=output_tokens,
                 est_cost_usd=round(self._cost(input_tokens, output_tokens), 6),
                 text=text, tool_calls=tool_calls)

    def tool_call(self, *, name: str, args: dict, result: Any, ok: bool, latency_ms: int) -> None:
        self.totals["tool_calls"] += 1
        self.totals["tool_latency_ms"] += latency_ms
        self.log("tool_call", step=self.step, name=name, args=args, ok=ok,
                 latency_ms=latency_ms, result=result)

    def _cost(self, tin: int, tout: int) -> float:
        return tin / 1e6 * self.price_in + tout / 1e6 * self.price_out

    def summary(self) -> dict:
        t = self.totals
        return {**t, "total_tokens": t["input_tokens"] + t["output_tokens"],
                "est_cost_usd": round(self._cost(t["input_tokens"], t["output_tokens"]), 6),
                "wall_ms": int((time.perf_counter() - self.started) * 1000)}

    def end(self, status: str = "ok") -> dict:
        s = self.summary()
        self.log("run_end", status=status, **s)
        return s


class Timer:
    def __enter__(self):
        self.t0 = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.ms = int((time.perf_counter() - self.t0) * 1000)
        return False
