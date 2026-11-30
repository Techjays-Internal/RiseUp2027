"""Step-by-step run trace: every model call and tool call, with tokens and latency."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import config


@dataclass
class Trace:
    engine: str
    model: str
    invoice: str
    run_id: str = ""
    started_at: str = ""
    status: str = "running"
    decision: dict | None = None
    error: str | None = None
    steps: list[dict] = field(default_factory=list)
    totals: dict = field(default_factory=dict)
    on_event: Callable[[dict], None] | None = field(default=None, repr=False)
    _t0: float = field(default=0.0, repr=False)

    def __post_init__(self) -> None:
        now = datetime.now(timezone.utc)
        self.started_at = now.isoformat(timespec="seconds")
        self.run_id = f"{now:%Y%m%dT%H%M%S}-{Path(self.invoice).stem}-{uuid.uuid4().hex[:6]}"
        self._t0 = time.perf_counter()

    def add(self, **event: object) -> None:
        self.steps.append(event)
        if self.on_event:
            self.on_event(event)

    def finish(self, status: str, decision: dict | None = None, error: str | None = None) -> "Trace":
        self.status, self.decision, self.error = status, decision, error
        model_steps = [s for s in self.steps if s["type"] == "model_call"]
        self.totals = {
            "model_calls": len(model_steps),
            "tool_calls": sum(1 for s in self.steps if s["type"] == "tool_call"),
            "prompt_tokens": sum(s.get("prompt_tokens") or 0 for s in model_steps),
            "completion_tokens": sum(s.get("completion_tokens") or 0 for s in model_steps),
            "model_latency_ms": sum(s.get("latency_ms", 0) for s in model_steps),
            "wall_ms": round((time.perf_counter() - self._t0) * 1000),
        }
        return self

    def save(self, directory: Path | None = None) -> Path:
        out_dir = directory or config.TRACE_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{self.run_id}.json"
        data = {k: v for k, v in asdict(self).items() if not k.startswith("_") and k != "on_event"}
        path.write_text(json.dumps(data, indent=2))
        return path


def ms_since(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)
