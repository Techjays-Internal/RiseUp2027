"""Step-by-step run trace: one JSON line per event in runs/<run_id>.jsonl.

Events: run_start, turn_start, model_call (purpose, latency, tokens, tool calls asked),
emotion (the read + the guidance code derived from it), tool_call (args, result,
latency), approval, turn_end, run_end (totals).
"""

import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.wrapper import WrapperModel

from .config import ROOT


@dataclass
class Tracer:
    run_dir: Path = ROOT / "runs"
    run_id: str = field(default_factory=lambda: datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6])
    turn: int = 0
    totals: dict = field(default_factory=lambda: {"model_calls": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "model_ms": 0})
    events: list = field(default_factory=list)

    @property
    def path(self) -> Path:
        return self.run_dir / f"{self.run_id}.jsonl"

    def log(self, event: str, **data) -> None:
        rec = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "run_id": self.run_id, "turn": self.turn, "event": event, **data}
        self.events.append(rec)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(rec, default=str) + "\n")


class TracedModel(WrapperModel):
    """Wraps the model so every request is timed and its token usage logged."""

    def __init__(self, wrapped, tracer: Tracer, purpose: str):
        super().__init__(wrapped)
        self.tracer, self.purpose = tracer, purpose

    async def request(self, messages, model_settings, model_request_parameters) -> ModelResponse:
        t0 = time.perf_counter()
        resp = await super().request(messages, model_settings, model_request_parameters)
        ms = int((time.perf_counter() - t0) * 1000)
        u = resp.usage
        t = self.tracer.totals
        t["model_calls"] += 1
        t["input_tokens"] += u.input_tokens or 0
        t["output_tokens"] += u.output_tokens or 0
        t["model_ms"] += ms
        self.tracer.log(
            "model_call",
            purpose=self.purpose,
            model=resp.model_name,
            latency_ms=ms,
            input_tokens=u.input_tokens,
            output_tokens=u.output_tokens,
            tool_calls=[{"tool": p.tool_name, "args": p.args} for p in resp.parts if isinstance(p, ToolCallPart)],
            text=" ".join(p.content for p in resp.parts if isinstance(p, TextPart))[:400],
        )
        return resp
