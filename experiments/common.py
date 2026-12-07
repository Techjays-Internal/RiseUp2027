"""Shared setup for the Wednesday framework spikes.

Everything a spike needs that is NOT framework-specific comes from Tuesday's
code in backend/src (imported read-only, never modified), so the three spikes
use the same endpoint, model, data tools, system prompt and question:

- config.load_settings()               -> same .env / subAPI endpoint / model
- tools.mutual_fund_tools.MutualFundTools -> same MFapi.in data layer
- agent.agent_loop.SYSTEM_PROMPT       -> same instructions
- evals/test_cases.json (T3_multi_tool) -> same question

SpikeTrace is a small, uniform trace format. Each spike fills it from its
framework's OWN hook (LangChain callbacks, LangGraph nodes/stream, CrewAI event
listeners) so traces can be compared side by side.
"""

import json
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))

from agent.agent_loop import SYSTEM_PROMPT  # noqa: E402
from config import Settings, load_settings  # noqa: E402
from tools.mutual_fund_tools import MutualFundTools  # noqa: E402

QUESTION = next(
    case["question"]
    for case in json.loads((ROOT / "evals" / "test_cases.json").read_text())["cases"]
    if case["id"] == "T3_multi_tool"
)

__all__ = ["QUESTION", "SYSTEM_PROMPT", "MutualFundTools", "Settings", "SpikeTrace", "load_settings", "tool_status"]


def tool_status(result: Any) -> str:
    """'ok' / 'error' from a tool result (dict or JSON string)."""
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except ValueError:
            return "error" if "error" in result.lower() else "unknown"
    if isinstance(result, dict):
        return "ok" if result.get("ok") else "error"
    return "unknown"


@dataclass
class SpikeTrace:
    framework: str
    question: str
    model: str
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "running"
    final_answer: str | None = None
    model_calls: list[dict] = field(default_factory=list)
    tool_calls: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    started: float = field(default_factory=time.perf_counter)
    wall_ms: float | None = None

    def model_call(self, latency_ms: float | None, usage: dict | None, requested_tools: list[str] | None = None,
                   **extra: Any) -> None:
        self.model_calls.append({
            "n": len(self.model_calls) + 1,
            "latency_ms": None if latency_ms is None else round(latency_ms, 1),
            "usage": usage if usage else "unavailable",
            "requested_tools": requested_tools or [],
            **extra,
        })

    def tool_call(self, name: str, arguments: Any, result: Any, latency_ms: float | None, status: str | None = None) -> None:
        self.tool_calls.append({
            "n": len(self.tool_calls) + 1,
            "name": name,
            "arguments": arguments,
            "status": status or tool_status(result),
            "latency_ms": None if latency_ms is None else round(latency_ms, 1),
            "result": result,
        })

    def finish(self, status: str, answer: str | None) -> "SpikeTrace":
        self.status = status
        self.final_answer = answer
        self.wall_ms = round((time.perf_counter() - self.started) * 1000, 1)
        return self

    def total_tokens(self) -> dict | str:
        if not self.model_calls or any(not isinstance(c["usage"], dict) for c in self.model_calls):
            return "unavailable"
        keys = ("prompt_tokens", "completion_tokens", "total_tokens")
        return {k: sum(c["usage"].get(k) or 0 for c in self.model_calls) for k in keys}

    def to_dict(self) -> dict:
        data = asdict(self)
        data.pop("started")
        data["summary"] = {
            "model_call_count": len(self.model_calls),
            "tool_call_count": len(self.tool_calls),
            "tool_sequence": [f"{t['name']}({json.dumps(t['arguments'], ensure_ascii=False)})" for t in self.tool_calls],
            "wall_ms": self.wall_ms,
            "tokens": self.total_tokens(),
        }
        return data

    def render(self, max_chars: int = 220) -> str:
        lines = [f"--- {self.framework} trace run={self.run_id} status={self.status} wall={self.wall_ms} ms"]
        for c in self.model_calls:
            lines.append(f"  MODEL #{c['n']}  {c['latency_ms']} ms  usage={c['usage']}  tools={c['requested_tools']}")
        for t in self.tool_calls:
            res = json.dumps(t["result"], ensure_ascii=False) if not isinstance(t["result"], str) else t["result"]
            lines.append(f"  TOOL  #{t['n']}  {t['name']}({json.dumps(t['arguments'], ensure_ascii=False)}) "
                         f"status={t['status']} {t['latency_ms']} ms -> {res[:max_chars]}")
        lines.append(f"  totals: model_calls={len(self.model_calls)} tool_calls={len(self.tool_calls)} tokens={self.total_tokens()}")
        for e in self.errors:
            lines.append(f"  ERROR: {e}")
        for n in self.notes:
            lines.append(f"  NOTE: {n}")
        return "\n".join(lines)

    def save(self, scenario: str) -> Path:
        directory = ROOT / "traces" / "experiments"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{self.framework}_{scenario}_{self.run_id}.json"
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False, default=str))
        return path
