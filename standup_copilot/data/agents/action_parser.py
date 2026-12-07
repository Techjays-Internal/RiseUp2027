"""Parses a tool action out of free-form model text (text tool mode)."""
import json
import re
from dataclasses import dataclass

from standup_copilot.domain.usecases.submission_validator import SUBMIT_TOOL_NAME

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


@dataclass
class ParsedAction:
    tool: str
    args: dict


def _first_json_object(text: str) -> object | None:
    decoder = json.JSONDecoder()
    for start, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            continue
        return obj
    return None


def parse_action(content: str | None) -> ParsedAction | None:
    if not content:
        return None
    fenced = _FENCE.search(content)
    obj = _first_json_object(fenced.group(1) if fenced else content)
    if obj is None and fenced:
        obj = _first_json_object(content)
    if not isinstance(obj, dict):
        return None
    if "tool" in obj:
        tool, args = obj["tool"], obj.get("args", {})
        if isinstance(tool, str) and isinstance(args, dict):
            return ParsedAction(tool, args)
        return None
    if "items" in obj:
        return ParsedAction(SUBMIT_TOOL_NAME, obj)
    return None
