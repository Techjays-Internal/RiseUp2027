"""Step-by-step run trace: every model call and tool call, with tokens and latency.
Saved as JSON under traces/ (git-ignored) and returned to the caller."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .config import settings


@dataclass
class Trace:
    question: str
    model: str
    run_id: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:6])
    events: list[dict] = field(default_factory=list)
    on_event: Callable[[dict], None] | None = None  # live hook, e.g. the demo CLI
    _t0: float = field(default_factory=time.perf_counter)

    def _add(self, event: dict) -> None:
        self.events.append(event)
        if self.on_event:
            self.on_event(event)

    def model_call(self, step: int, ms: int, prompt_tokens: int, completion_tokens: int, output: dict) -> None:
        self._add({"step": step, "type": "model_call", "ms": ms,
                            "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
                            "output": output})

    def tool_call(self, step: int, name: str, args: dict, ms: int, result: dict) -> None:
        self._add({"step": step, "type": "tool_call", "tool": name, "args": args, "ms": ms, "result": result})

    def note(self, step: int, message: str) -> None:
        self._add({"step": step, "type": "note", "message": message})

    def summary(self) -> dict:
        calls = [e for e in self.events if e["type"] == "model_call"]
        return {
            "model_calls": len(calls),
            "tool_calls": sum(1 for e in self.events if e["type"] == "tool_call"),
            "prompt_tokens": sum(e["prompt_tokens"] for e in calls),
            "completion_tokens": sum(e["completion_tokens"] for e in calls),
            "latency_s": round(time.perf_counter() - self._t0, 2),
        }

    def save(self, result: dict) -> str:
        settings.trace_dir.mkdir(exist_ok=True)
        path = settings.trace_dir / f"{self.run_id}.json"
        path.write_text(json.dumps({"run_id": self.run_id, "question": self.question, "model": self.model,
                                    "result": result, "summary": self.summary(), "events": self.events},
                                   indent=2, default=str))
        return str(path)
