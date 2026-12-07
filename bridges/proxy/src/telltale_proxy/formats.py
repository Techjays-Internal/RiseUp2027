"""Provider wire formats: OpenAI chat completions and Anthropic messages, incl. streaming.

Used by the cassette upstream (script mode renders shorthand replies into the caller's
format), the mock upstream and the recorder (SSE parsing). Pure functions, no I/O.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

OPENAI = "openai"
ANTHROPIC = "anthropic"
FORMATS = (OPENAI, ANTHROPIC)

# Fixed `created` timestamp in synthesized OpenAI bodies, so replays are byte-identical.
FIXED_CREATED = 1_700_000_000
STREAM_TEXT_CHUNK = 16  # characters per synthesized text delta


def format_for_path(path: str) -> str | None:
    """Which provider format a request path speaks (``None`` if unknown)."""
    path = path.rstrip("/")
    if path.endswith("/messages"):
        return ANTHROPIC
    if path.endswith("/chat/completions"):
        return OPENAI
    return None


def last_user_text(body: dict[str, Any]) -> str:
    """Text of the last user message (both formats), '' if none."""
    for msg in reversed(body.get("messages") or []):
        if not isinstance(msg, dict) or msg.get("role") != "user":
            continue
        content = msg.get("content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = [
                str(p.get("text", ""))
                for p in content
                if isinstance(p, dict) and p.get("type") in ("text", "input_text")
            ]
            if parts:
                return " ".join(parts)
    return ""


@dataclass(slots=True)
class ToolCall:
    name: str
    input: dict[str, Any] = field(default_factory=dict)
    id: str | None = None


@dataclass(slots=True)
class ScriptedReply:
    """A provider-neutral assistant turn, rendered into either format."""

    text: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str | None = None
    usage_in: int = 0
    usage_out: int = 0
    cache_read: int = 0
    cache_write: int = 0
    response_id: str = "scripted"


def _tool_id(fmt: str, call: ToolCall, response_id: str, index: int) -> str:
    if call.id:
        return call.id
    prefix = "toolu_" if fmt == ANTHROPIC else "call_"
    return f"{prefix}{response_id}_{index}"


def render_reply(fmt: str, reply: ScriptedReply, *, model: str) -> dict[str, Any]:
    """Full (non-streaming) response body in ``fmt`` for ``reply``."""
    if fmt == ANTHROPIC:
        content: list[dict[str, Any]] = []
        if reply.text:
            content.append({"type": "text", "text": reply.text})
        for i, call in enumerate(reply.tool_calls):
            content.append(
                {
                    "type": "tool_use",
                    "id": _tool_id(fmt, call, reply.response_id, i),
                    "name": call.name,
                    "input": call.input,
                }
            )
        stop = reply.stop_reason or ("tool_use" if reply.tool_calls else "end_turn")
        return {
            "id": f"msg_{reply.response_id}",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": content,
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {
                "input_tokens": reply.usage_in,
                "output_tokens": reply.usage_out,
                "cache_read_input_tokens": reply.cache_read,
                "cache_creation_input_tokens": reply.cache_write,
            },
        }
    message: dict[str, Any] = {"role": "assistant", "content": reply.text}
    if reply.tool_calls:
        message["tool_calls"] = [
            {
                "id": _tool_id(fmt, call, reply.response_id, i),
                "type": "function",
                "function": {"name": call.name, "arguments": json.dumps(call.input)},
            }
            for i, call in enumerate(reply.tool_calls)
        ]
    finish = reply.stop_reason or ("tool_calls" if reply.tool_calls else "stop")
    return {
        "id": f"chatcmpl-{reply.response_id}",
        "object": "chat.completion",
        "created": FIXED_CREATED,
        "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {
            "prompt_tokens": reply.usage_in,
            "completion_tokens": reply.usage_out,
            "total_tokens": reply.usage_in + reply.usage_out,
            "prompt_tokens_details": {"cached_tokens": reply.cache_read},
        },
    }


def _chunks(text: str, size: int = STREAM_TEXT_CHUNK) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)] or [""]


def _openai_stream(full: dict[str, Any]) -> list[dict[str, Any]]:
    base = {
        "id": full.get("id"),
        "object": "chat.completion.chunk",
        "created": full.get("created", FIXED_CREATED),
        "model": full.get("model"),
    }
    choice = (full.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    events: list[dict[str, Any]] = []

    def emit(delta: dict[str, Any], finish: str | None = None) -> None:
        payload = dict(base, choices=[{"index": 0, "delta": delta, "finish_reason": finish}])
        events.append({"event": None, "data": json.dumps(payload)})

    emit({"role": "assistant", "content": ""})
    if message.get("content"):
        for piece in _chunks(message["content"]):
            emit({"content": piece})
    for i, call in enumerate(message.get("tool_calls") or []):
        fn = call.get("function") or {}
        emit(
            {
                "tool_calls": [
                    {
                        "index": i,
                        "id": call.get("id"),
                        "type": "function",
                        "function": {"name": fn.get("name"), "arguments": ""},
                    }
                ]
            }
        )
        emit({"tool_calls": [{"index": i, "function": {"arguments": fn.get("arguments", "")}}]})
    emit({}, choice.get("finish_reason") or "stop")
    if full.get("usage"):
        usage_chunk = dict(base, choices=[], usage=full["usage"])
        events.append({"event": None, "data": json.dumps(usage_chunk)})
    events.append({"event": None, "data": "[DONE]"})
    return events


def _anthropic_stream(full: dict[str, Any]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []

    def emit(kind: str, payload: dict[str, Any]) -> None:
        events.append({"event": kind, "data": json.dumps(dict({"type": kind}, **payload))})

    usage = dict(full.get("usage") or {})
    start_usage = dict(usage, output_tokens=min(1, usage.get("output_tokens", 0)))
    start_msg = {k: v for k, v in full.items() if k not in ("content", "usage")}
    start_msg.update(content=[], stop_reason=None, stop_sequence=None, usage=start_usage)
    emit("message_start", {"message": start_msg})
    for index, block in enumerate(full.get("content") or []):
        if block.get("type") == "tool_use":
            emit(
                "content_block_start",
                {"index": index, "content_block": dict(block, input={})},
            )
            emit(
                "content_block_delta",
                {
                    "index": index,
                    "delta": {
                        "type": "input_json_delta",
                        "partial_json": json.dumps(block.get("input", {})),
                    },
                },
            )
        else:
            emit("content_block_start", {"index": index, "content_block": dict(block, text="")})
            for piece in _chunks(block.get("text", "")):
                emit(
                    "content_block_delta",
                    {"index": index, "delta": {"type": "text_delta", "text": piece}},
                )
        emit("content_block_stop", {"index": index})
    emit(
        "message_delta",
        {
            "delta": {"stop_reason": full.get("stop_reason"), "stop_sequence": None},
            "usage": {"output_tokens": usage.get("output_tokens", 0)},
        },
    )
    emit("message_stop", {})
    return events


def synthesize_stream(fmt: str, full: dict[str, Any]) -> list[dict[str, Any]]:
    """Split a full response body into SSE events ``[{"event": str|None, "data": str}]``."""
    return _anthropic_stream(full) if fmt == ANTHROPIC else _openai_stream(full)


def sse_encode(event: dict[str, Any]) -> str:
    """One SSE event as wire text."""
    head = f"event: {event['event']}\n" if event.get("event") else ""
    return f"{head}data: {event['data']}\n\n"


class SSEParser:
    """Incremental SSE parser: feed bytes, get complete events ``{"event", "data"}``."""

    def __init__(self) -> None:
        self._buf = ""

    def feed(self, data: bytes | str) -> list[dict[str, Any]]:
        if isinstance(data, bytes):
            data = data.decode("utf-8", "replace")
        self._buf += data.replace("\r\n", "\n")
        out = []
        while "\n\n" in self._buf:
            raw, self._buf = self._buf.split("\n\n", 1)
            event = _parse_event(raw)
            if event is not None:
                out.append(event)
        return out

    def flush(self) -> list[dict[str, Any]]:
        raw, self._buf = self._buf, ""
        event = _parse_event(raw)
        return [event] if event is not None else []


def _parse_event(raw: str) -> dict[str, Any] | None:
    name: str | None = None
    data_lines: list[str] = []
    for line in raw.split("\n"):
        if not line or line.startswith(":"):
            continue
        key, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if key == "event":
            name = value
        elif key == "data":
            data_lines.append(value)
    if name is None and not data_lines:
        return None
    return {"event": name, "data": "\n".join(data_lines)}


def error_body(fmt: str, status: int, message: str, err_type: str | None = None) -> dict[str, Any]:
    """Provider-shaped error body, so the caller's SDK raises its normal API error."""
    if fmt == ANTHROPIC:
        kind = err_type or {
            400: "invalid_request_error",
            401: "authentication_error",
            404: "not_found_error",
            504: "timeout_error",
        }.get(status, "api_error")
        return {"type": "error", "error": {"type": kind, "message": message}}
    kind = err_type or ("not_found_error" if status == 404 else "api_error")
    return {"error": {"message": message, "type": kind, "code": str(status)}}
