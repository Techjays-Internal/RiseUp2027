"""Step-by-step run trace: one JSONL file per run with model calls, tool calls, tokens and latency."""
from __future__ import annotations

import json
import os
import secrets
import time
from datetime import datetime
from pathlib import Path

from .config import PROJECT_ROOT
from .pricing import cost_usd

MAX_RESULT = 2000


class Tracer:
    def __init__(self, mode: str, runs_dir: Path | None = None):
        runs_dir = Path(runs_dir) if runs_dir else PROJECT_ROOT / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        # pid + a short random part: runs started in the same microsecond (parallel evals, two terminals) must
        # never share a file — found in Week 2 when three engines were started together.
        self.path = runs_dir / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{os.getpid()}-{secrets.token_hex(2)}-{mode}.jsonl"
        self.mode = mode
        self._t0 = time.monotonic()
        self._s = {"model_calls": 0, "tool_calls": 0, "prompt_tokens": 0, "completion_tokens": 0,
                   "model_latency_s": 0.0, "tool_latency_s": 0.0, "errors": 0, "retries": 0, "cost_usd": 0.0,
                   "loop_blocks": 0, "nudges": 0}

    def _write(self, rec: dict) -> None:
        rec = {"ts": datetime.now().isoformat(timespec="milliseconds"), **rec}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    def model_step(self, model: str, messages_count: int, response, latency_s: float, output=None) -> None:
        u = getattr(response, "usage", None)
        pt, ct = (getattr(u, "prompt_tokens", 0) or 0, getattr(u, "completion_tokens", 0) or 0) if u else (0, 0)
        self._s["model_calls"] += 1
        self._s["prompt_tokens"] += pt
        self._s["completion_tokens"] += ct
        self._s["model_latency_s"] += latency_s
        cost = cost_usd(model, pt, ct)
        if cost is not None:
            self._s["cost_usd"] = round(self._s["cost_usd"] + cost, 6)
        self._write({"type": "model", "step": self._s["model_calls"], "model": model, "messages": messages_count,
                     "prompt_tokens": pt, "completion_tokens": ct, "cost_usd": cost,
                     "latency_s": round(latency_s, 3), "output": output})

    def tool_step(self, name: str, args, result: str, latency_s: float) -> None:
        self._s["tool_calls"] += 1
        self._s["tool_latency_s"] += latency_s
        if str(result).startswith("ERROR") or '"error"' in str(result)[:50]:
            self._s["errors"] += 1
        if str(result).startswith("ERROR: repeated call"):
            self._s["loop_blocks"] += 1
        self._write({"type": "tool", "name": name, "args": args, "result": str(result)[:MAX_RESULT],
                     "latency_s": round(latency_s, 4)})

    def guard_step(self, name: str, detail: str) -> None:
        """A harness guard stepped in (e.g. the completion check reminding the model to finish)."""
        self._s["nudges"] += 1
        self._write({"type": "guard", "name": name, "detail": detail[:MAX_RESULT]})

    def retry_step(self, where: str, attempt: int, error: str, delay_s: float) -> None:
        self._s["retries"] += 1
        self._write({"type": "retry", "where": where, "attempt": attempt, "error": error[:MAX_RESULT],
                     "delay_s": round(delay_s, 3)})

    def error_step(self, where: str, message: str, latency_s: float) -> None:
        self._s["errors"] += 1
        self._write({"type": "error", "where": where, "message": message[:MAX_RESULT], "latency_s": round(latency_s, 3)})

    def finish(self, outcome: str) -> dict:
        s = {**self._s, "mode": self.mode, "outcome": outcome,
             "total_latency_s": round(time.monotonic() - self._t0, 3), "trace": str(self.path)}
        self._write({"type": "summary", **s})
        return s
