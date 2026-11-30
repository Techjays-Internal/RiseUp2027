"""Step-by-step trace of one agent run: model calls, tool calls, results, tokens, latency.

Each step is printed as it happens (for live demos) and the whole run is saved
as one JSON file under traces/.
"""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from pathlib import Path


def _short(value, limit: int = 150) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


class Trace:
    def __init__(self, agent: str, model: str, user_message: str, echo: bool = True):
        self.run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.agent = agent
        self.model = model
        self.user_message = user_message
        self.echo = echo
        self.steps: list[dict] = []
        self.answer: str | None = None
        self.stopped: str | None = None
        self.started_at = datetime.now().isoformat(timespec="seconds")
        self._t0 = time.perf_counter()
        self.total_ms = 0

    def _add(self, step: dict) -> None:
        step = {"step": len(self.steps) + 1, **step}
        self.steps.append(step)
        if self.echo:
            print(self._line(step), flush=True)

    def model_call(self, latency_ms: int, usage: dict | None, content, tool_calls: list[dict]) -> None:
        usage = usage or {}
        self._add({
            "kind": "model",
            "latency_ms": latency_ms,
            "input_tokens": usage.get("prompt_tokens"),
            "output_tokens": usage.get("completion_tokens"),
            "content": content,
            "tool_calls": tool_calls,
        })

    def tool_call(self, name: str, args: dict, result: dict, latency_ms: int) -> None:
        self._add({"kind": "tool", "name": name, "args": args, "result": result, "latency_ms": latency_ms})

    def error(self, message: str) -> None:
        self._add({"kind": "error", "message": message})

    def finish(self, answer: str, stopped: str) -> None:
        self.answer, self.stopped = answer, stopped
        self.total_ms = int((time.perf_counter() - self._t0) * 1000)
        if self.echo:
            t = self.totals()
            print(f"  = {stopped}: {t['model_calls']} model call(s), {t['tool_calls']} tool call(s), "
                  f"{t['input_tokens']} in / {t['output_tokens']} out tokens, {self.total_ms} ms", flush=True)

    def tools_called(self) -> list[str]:
        return [s["name"] for s in self.steps if s["kind"] == "tool"]

    def totals(self) -> dict:
        models = [s for s in self.steps if s["kind"] == "model"]
        return {
            "model_calls": len(models),
            "tool_calls": len(self.tools_called()),
            "input_tokens": sum(s["input_tokens"] or 0 for s in models),
            "output_tokens": sum(s["output_tokens"] or 0 for s in models),
            "model_latency_ms": sum(s["latency_ms"] for s in models),
            "total_ms": self.total_ms,
        }

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "agent": self.agent,
            "model": self.model,
            "started_at": self.started_at,
            "user_message": self.user_message,
            "answer": self.answer,
            "stopped": self.stopped,
            "totals": self.totals(),
            "steps": self.steps,
        }

    def save(self, directory: Path) -> Path:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"run-{self.run_id}.json"
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    @staticmethod
    def _line(step: dict) -> str:
        n = step["step"]
        if step["kind"] == "model":
            tokens = f"in={step['input_tokens']} out={step['output_tokens']}"
            if step["tool_calls"]:
                what = "calls " + ", ".join(c["name"] for c in step["tool_calls"])
            else:
                what = "answers"
            return f"  [{n}] model  {step['latency_ms']:>6} ms  {tokens:<18} {what}"
        if step["kind"] == "tool":
            return (f"  [{n}] tool   {step['latency_ms']:>6} ms  {step['name']}({_short(step['args'], 90)})"
                    f" -> {_short(step['result'])}")
        return f"  [{n}] error  {step['message']}"
