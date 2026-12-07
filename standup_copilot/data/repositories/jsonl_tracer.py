"""Tracer that appends one JSON object per step to a timestamped .jsonl file."""
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from standup_copilot.domain.entities.pricing import Pricing
from standup_copilot.domain.repositories.tracer import Tracer


class JsonlTracer(Tracer):
    def __init__(self, engine: str, directory: Path = Path("traces"),
                 pricing: Pricing | None = None) -> None:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = directory / f"{stamp}-{engine}.jsonl"
        n = 1
        while path.exists():
            n += 1
            path = directory / f"{stamp}-{engine}-{n}.jsonl"
        path.touch()
        self._path = path
        self._steps = 0
        self._model_calls = 0
        self._tool_calls = 0
        self._tokens_in = 0
        self._tokens_out = 0
        self._latency_ms = 0
        self._pricing = pricing
        self._cost_usd = 0.0

    def log(
        self,
        kind: Literal["model", "tool", "submit", "error"],
        name: str,
        input: Any,
        output: Any,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        latency_ms: int | None = None,
        error: str | None = None,
    ) -> None:
        self._steps += 1
        self._model_calls += kind == "model"
        self._tool_calls += kind == "tool"
        self._tokens_in += tokens_in or 0
        self._tokens_out += tokens_out or 0
        self._latency_ms += latency_ms or 0
        cost = (self._pricing.cost(tokens_in, tokens_out)
                if self._pricing and kind == "model" else None)
        self._cost_usd += cost or 0.0
        record = {
            "step": self._steps, "kind": kind, "name": name,
            "input": input, "output": output,
            "tokens_in": tokens_in, "tokens_out": tokens_out,
            "latency_ms": latency_ms, "cost_usd": cost, "error": error,
        }
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")

    def summary(self) -> dict:
        return {
            "steps": self._steps,
            "model_calls": self._model_calls,
            "tool_calls": self._tool_calls,
            "tokens_in": self._tokens_in,
            "tokens_out": self._tokens_out,
            "latency_ms": self._latency_ms,
            "cost_usd": round(self._cost_usd, 6),
        }

    @property
    def location(self) -> str:
        return str(self._path)
