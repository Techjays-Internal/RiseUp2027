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


def estimate_cost(prompt_tokens: int | None, completion_tokens: int | None,
                  price_in: float | None, price_out: float | None) -> float | None:
    """Estimated USD for one model call: tokens x list price per million tokens.
    None when the model is not priced or the endpoint reported no token counts."""
    if price_in is None or price_out is None or prompt_tokens is None or completion_tokens is None:
        return None
    return round((prompt_tokens * price_in + completion_tokens * price_out) / 1_000_000, 6)


@dataclass
class Trace:
    engine: str
    model: str
    invoice: str
    # list prices (USD per million tokens) used for cost_usd; None = not priced
    price_in_per_mtok: float | None = None
    price_out_per_mtok: float | None = None
    faults: list | None = None  # injected faults, when testing the harness (see faults.py)
    resumed_from: str | None = None  # run id this run continues (invoice-agent resume)
    thread_id: str | None = None     # checkpoint thread holding this run's saved state
    run_id: str = ""
    started_at: str = ""
    status: str = "running"
    decision: dict | None = None
    payment: dict | None = None      # what happened to the payment after an APPROVE (confirm step)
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
        if event.get("type") == "model_call" and not event.get("error"):
            event["cost_usd"] = estimate_cost(event.get("prompt_tokens"), event.get("completion_tokens"),
                                              self.price_in_per_mtok, self.price_out_per_mtok)
        self.steps.append(event)
        if self.on_event:
            self.on_event(event)

    def retry_logger(self, step: int, target: str) -> Callable[[int, str, float], None]:
        """on_retry callback that records each retry (what failed, how long we wait) in the trace."""
        def log(attempt: int, error: str, wait_s: float) -> None:
            self.add(step=step, type="retry", target=target, attempt=attempt, error=error,
                     wait_ms=round(wait_s * 1000))
        return log

    def finish(self, status: str, decision: dict | None = None, error: str | None = None,
               payment: dict | None = None) -> "Trace":
        self.status, self.decision, self.error, self.payment = status, decision, error, payment
        model_steps = [s for s in self.steps if s["type"] == "model_call"]
        self.totals = {
            "model_calls": len(model_steps),
            "tool_calls": sum(1 for s in self.steps if s["type"] == "tool_call"),
            "retries": sum(1 for s in self.steps if s["type"] == "retry"),
            "prompt_tokens": sum(s.get("prompt_tokens") or 0 for s in model_steps),
            "completion_tokens": sum(s.get("completion_tokens") or 0 for s in model_steps),
            "model_latency_ms": sum(s.get("latency_ms", 0) for s in model_steps),
            # estimated: None if any call could not be priced
            "cost_usd": (None if any(s.get("cost_usd") is None for s in model_steps if not s.get("error"))
                         else round(sum(s.get("cost_usd") or 0 for s in model_steps), 6)),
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
