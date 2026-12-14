"""Cassette request keys: sha256 of a normalised request.

The key covers what decides the model's answer: format, model, system prompt, messages,
tools, tool choice, temperature and whether the caller streams. Volatile values are
replaced by stable placeholders so the same logical request gets the same key across runs:
tool-call IDs (renumbered in order of appearance), UUIDs, ISO timestamps and dates inside
strings, and provider bookkeeping such as ``cache_control``.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

KEY_FIELDS = ("model", "system", "messages", "tools", "tool_choice", "temperature", "stream")
_ID_FIELDS = {"id", "tool_call_id", "tool_use_id"}
_DROP_FIELDS = {"cache_control", "citations"}

_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_TS_RE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?\b"
)


def _scrub_text(text: str) -> str:
    return _TS_RE.sub("<ts>", _UUID_RE.sub("<uuid>", text))


class _Normaliser:
    def __init__(self) -> None:
        self.ids: dict[str, str] = {}

    def _id(self, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        if value not in self.ids:
            self.ids[value] = f"<id{len(self.ids)}>"
        return self.ids[value]

    def walk(self, node: Any) -> Any:
        if isinstance(node, dict):
            out = {}
            for k, v in node.items():
                if k in _DROP_FIELDS:
                    continue
                out[k] = self._id(v) if k in _ID_FIELDS else self.walk(v)
            return out
        if isinstance(node, list):
            return [self.walk(v) for v in node]
        if isinstance(node, str):
            return _scrub_text(node)
        return node


def normalise_request(fmt: str, body: dict[str, Any]) -> dict[str, Any]:
    """The key-relevant, volatility-free view of a provider request body."""
    norm = _Normaliser()
    out: dict[str, Any] = {"format": fmt}
    for field in KEY_FIELDS:
        if field == "stream":
            out["stream"] = bool(body.get("stream"))
        elif body.get(field) is not None:
            out[field] = norm.walk(body[field])
    # OpenAI puts the system prompt in messages; Anthropic has a top-level `system`. Both
    # stay where the provider put them, which is already stable per format.
    return out


def request_key(normalised: dict[str, Any]) -> str:
    """sha256 hex of the canonical JSON of a normalised request."""
    canonical = json.dumps(normalised, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def messages_of(normalised: dict[str, Any]) -> list[Any]:
    """Messages (with an Anthropic system prompt first) for prefix matching."""
    msgs = list(normalised.get("messages") or [])
    if normalised.get("system") is not None:
        msgs.insert(0, {"role": "system", "content": normalised["system"]})
    return msgs
