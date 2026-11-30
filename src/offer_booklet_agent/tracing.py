"""Step-by-step run trace: every model call and tool call, with tokens and latency.

Each run writes traces/<run_id>.jsonl (one JSON event per line) and keeps the
events in memory so the CLI and the eval runner can summarise them.
"""

import json
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import TRACES_DIR


def new_run_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


class Tracer:
    def __init__(self, run_id: str, agent_kind: str, user_input: str, out_dir: Path = TRACES_DIR):
        self.run_id = run_id
        self.events: list[dict] = []
        self.step = 0
        self._started = time.perf_counter()
        self._lock = threading.Lock()
        out_dir.mkdir(parents=True, exist_ok=True)
        self.path = out_dir / f"{run_id}.jsonl"
        self.log("run_start", agent=agent_kind, input=user_input)

    def log(self, event: str, **fields) -> dict:
        record = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "run_id": self.run_id,
                  "event": event, **fields}
        with self._lock:
            self.events.append(record)
            with self.path.open("a") as f:
                f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        return record

    def model_call(self, latency_ms: float, prompt_tokens: int | None, completion_tokens: int | None,
                   tool_calls: list[dict], text: str | None = None, error: str | None = None) -> None:
        self.step += 1
        self.log("model_call", step=self.step, latency_ms=round(latency_ms), prompt_tokens=prompt_tokens,
                 completion_tokens=completion_tokens, tool_calls=tool_calls, text=text, error=error)

    def tool_call(self, name: str, args: dict, result, latency_ms: float, error: str | None = None) -> None:
        self.log("tool_call", step=self.step, tool=name, args=args, result=result,
                 latency_ms=round(latency_ms), error=error)

    def totals(self) -> dict:
        calls = [e for e in self.events if e["event"] == "model_call"]
        return {
            "model_calls": len(calls),
            "tool_calls": sum(1 for e in self.events if e["event"] == "tool_call"),
            "prompt_tokens": sum(e["prompt_tokens"] or 0 for e in calls),
            "completion_tokens": sum(e["completion_tokens"] or 0 for e in calls),
            "latency_ms": round((time.perf_counter() - self._started) * 1000),
        }

    def finish(self, status: str, **fields) -> dict:
        totals = self.totals()
        self.log("run_end", status=status, **totals, **fields)
        return totals
