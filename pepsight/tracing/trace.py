import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TRACES_DIR = Path(__file__).resolve().parents[2] / "traces"
RESULT_PREVIEW_CHARS = 2000


@dataclass
class Step:
    index: int
    kind: str
    latency_ms: float
    details: dict[str, Any]


@dataclass
class Trace:
    question: str
    model: str
    started_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    steps: list[Step] = field(default_factory=list)
    outcome: str = ""
    answer: str = ""

    def add_model_call(self, latency_ms: float, message: Any) -> None:
        usage = message.usage_metadata or {}
        self._add(
            "model_call",
            latency_ms,
            {
                "finish_reason": message.response_metadata.get("finish_reason"),
                "input_tokens": usage.get("input_tokens", 0),
                "output_tokens": usage.get("output_tokens", 0),
                "tool_calls": [
                    {"name": call["name"], "arguments": call["args"]}
                    for call in message.tool_calls
                ]
                + [
                    {"name": call.get("name"), "invalid_arguments": call.get("args")}
                    for call in message.invalid_tool_calls
                ],
            },
        )

    def add_tool_call(
        self, latency_ms: float, name: str, tool_input: dict, result: str, is_error: bool
    ) -> None:
        self._add(
            "tool_call",
            latency_ms,
            {
                "name": name,
                "input": tool_input,
                "is_error": is_error,
                "result": result[:RESULT_PREVIEW_CHARS],
            },
        )

    def _add(self, kind: str, latency_ms: float, details: dict[str, Any]) -> None:
        step = Step(len(self.steps) + 1, kind, round(latency_ms, 1), details)
        self.steps.append(step)

    @property
    def totals(self) -> dict[str, Any]:
        model_steps = [s for s in self.steps if s.kind == "model_call"]
        return {
            "model_calls": len(model_steps),
            "tool_calls": sum(1 for s in self.steps if s.kind == "tool_call"),
            "input_tokens": sum(s.details["input_tokens"] for s in model_steps),
            "output_tokens": sum(s.details["output_tokens"] for s in model_steps),
            "latency_ms": round(sum(s.latency_ms for s in self.steps), 1),
        }

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["totals"] = self.totals
        return data

    def save(self, directory: Path = TRACES_DIR) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = directory / f"run-{stamp}.json"
        path.write_text(json.dumps(self.to_dict(), indent=2, default=str))
        return path
