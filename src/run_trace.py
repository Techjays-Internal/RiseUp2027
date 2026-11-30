"""Step-by-step run trace: model calls, tool calls, results, tokens and latency.

Each run writes one JSONL file to traces/ (one event per line) so a run can be replayed and audited.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

TRACES_DIR = Path(__file__).resolve().parent.parent / "traces"


class Trace:
    def __init__(self, question: str, model: str, out_dir: Path = TRACES_DIR):
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        self.path = out_dir / f"run_{stamp}.jsonl"
        self.started = time.perf_counter()
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.model_calls = 0
        self.tool_calls = 0
        self._write({"event": "run_start", "question": question, "model": model})

    def _write(self, event: dict) -> None:
        event = {"t": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), **event}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, default=str) + "\n")

    def model_call(self, step: int, latency_ms: int | None, usage, tool_calls: list[str], text: str | None) -> None:
        prompt = getattr(usage, "prompt_tokens", 0) or 0
        completion = getattr(usage, "completion_tokens", 0) or 0
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        self.model_calls += 1
        self._write({"event": "model_call", "step": step, "latency_ms": latency_ms,
                     "prompt_tokens": prompt, "completion_tokens": completion,
                     "tool_calls": tool_calls, "text": (text or "")[:500]})

    def tool_call(self, step: int, name: str, args: dict, result: dict, latency_ms: int | None) -> None:
        self.tool_calls += 1
        preview = json.dumps(result, default=str)
        self._write({"event": "tool_call", "step": step, "tool": name, "args": args,
                     "latency_ms": latency_ms, "error": result.get("error") if isinstance(result, dict) else None,
                     "result": preview if len(preview) <= 2000 else preview[:2000] + "...(truncated)"})

    def finish(self, stop_reason: str, answer: str | None) -> dict:
        summary = {
            "event": "run_end",
            "stop_reason": stop_reason,
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_latency_ms": int((time.perf_counter() - self.started) * 1000),
            "answer": answer,
        }
        self._write(summary)
        return summary
