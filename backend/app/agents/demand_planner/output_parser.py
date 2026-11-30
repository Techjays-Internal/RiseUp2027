"""Turn the agent's final message into a validated AgentReport."""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from app.schemas.agent import AgentReport

_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def _extract_json(text: str) -> str | None:
    if m := _FENCE.search(text):
        return m.group(1)
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else None


def parse_report(text: str) -> tuple[AgentReport | None, str | None]:
    """Return (report, error). On failure the caller keeps the raw text."""
    blob = _extract_json(text or "")
    if blob is None:
        return None, "The agent did not return JSON."
    try:
        return AgentReport.model_validate(json.loads(blob)), None
    except (json.JSONDecodeError, ValidationError) as exc:
        return None, f"The agent's JSON was invalid: {exc}"[:500]
