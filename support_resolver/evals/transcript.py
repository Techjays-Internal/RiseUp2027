"""Read the ordered tool calls of a run back from its trace segments."""

import json
from dataclasses import dataclass
from pathlib import Path

PAUSED = {"status": "paused_for_approval"}


@dataclass
class ToolCall:
    name: str
    args: dict
    result: object


def tool_calls(trace_paths: list[Path]) -> list[ToolCall]:
    """`tool_call` events in order across segments, without the ones that only paused for approval."""
    calls: list[ToolCall] = []
    for path in trace_paths:
        if not Path(path).exists():
            continue
        for line in Path(path).read_text().splitlines():
            if not line.strip():
                continue
            event = json.loads(line)
            if event.get("type") != "tool_call" or event.get("result") == PAUSED:
                continue
            args = event.get("args") or {}
            if isinstance(args, str):
                args = json.loads(args)
            calls.append(ToolCall(event["name"], args, event.get("result")))
    return calls
