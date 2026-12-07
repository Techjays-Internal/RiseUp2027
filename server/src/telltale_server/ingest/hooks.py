"""Claude Code hook payloads -> sessions and spans (M03-T05, LLD "Claude Code bridge").

| Hook             | Result                                                               |
|------------------|----------------------------------------------------------------------|
| SessionStart     | session row (source ``claude_code.session_id``)                      |
| UserPromptSubmit | ``user_input`` span (prompt in the payload)                          |
| PreToolUse       | outlet span: shell / file_write / file_read / network / tool_call    |
| PostToolUse      | ``tool_result`` span, child of the PreToolUse span                   |
| Stop             | session end; transcript path kept in ``ingest_extra`` for M11/M06    |
| anything else    | accepted (202), stored redacted in ``ingest_extra``, warning logged  |

Payloads are redacted again on arrival (the hook redacts too). Span IDs are deterministic
(``telltale_event_id`` if the bridge sends one, else derived from session + event +
tool_use_id or the payload), so a re-delivered hook is stored once.
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from telltale_core.ids import endpoint_id
from telltale_core.manifest import default_profile
from telltale_core.models import EndpointRecord, SpanRecord
from telltale_core.normalize import event_type_for_tool
from telltale_core.schema import (
    GEN_AI_TOOL_CALL_ID,
    TELLTALE_AGENT,
    TELLTALE_FILE_PATH,
    TELLTALE_WORKSPACE,
    CaptureLayer,
    EndpointKind,
    EventType,
    NameSource,
    Position,
)
from telltale_server.ingest.normalize import PreparedSpan, as_text, build_payload, redact_value
from telltale_server.ingest.otlp import IngestError

CLAUDE_CODE_REPO = "claude-code"
CLAUDE_CODE_AGENT = "claude-code"
SESSION_SOURCE = "claude_code.session_id"
KNOWN_EVENTS = frozenset({"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop"})
_CONTENT_KEYS = {"prompt", "tool_input", "tool_response", "session_id", "hook_event_name"}
_EVENT_KIND = {
    EventType.SHELL: (EndpointKind.SHELL, Position.OUTLET),
    EventType.FILE_WRITE: (EndpointKind.FILE, Position.OUTLET),
    EventType.FILE_READ: (EndpointKind.FILE, Position.INLET),
    EventType.NETWORK: (EndpointKind.NETWORK, Position.OUTLET),
    EventType.TOOL_CALL: (EndpointKind.TOOL, Position.OUTLET),
}


def claude_code_endpoint_id(tool_name: str) -> str:
    """Endpoint ID per Claude Code tool (``claude-code › Bash``)."""
    return endpoint_id(CLAUDE_CODE_REPO, "claude-code", tool_name, "tool")


# Claude Code tools whose results carry outside content into the session.
INJECTION_CHECKED_TOOLS = frozenset({"Bash", "WebFetch", "WebSearch", "Read"})


def claude_code_sensor_profile(tool_name: str, kind, position) -> list[str]:
    """Default profile for the tool's kind; shell tools also get the loop detector, since a
    coding agent retrying the same command is the classic loop (DECISIONS.md M04-D16)."""
    profile = default_profile(kind, position)
    extras = []
    if kind == "shell":
        extras.append("loop_detector")  # M04-D16
    if tool_name in INJECTION_CHECKED_TOOLS:
        extras.append("prompt_injection")  # their results bring outside text in (M06 follow-up)
    for sensor in extras:
        if sensor not in profile:
            profile.append(sensor)
    return profile


def claude_code_endpoint(tool_name: str) -> EndpointRecord:
    kind, position = _EVENT_KIND[event_type_for_tool(tool_name)]
    return EndpointRecord(
        endpoint_id=claude_code_endpoint_id(tool_name),
        repo_id=CLAUDE_CODE_REPO,
        name=f"claude-code › {tool_name}",
        description=f"Claude Code {tool_name} tool",
        position=position,
        kind=kind,
        symbol=tool_name,
        layer=CaptureLayer.L4,
        sensor_profile=claude_code_sensor_profile(tool_name, kind, position),
        name_source=NameSource.RUNTIME,
    )


def _hex(text: str, n: int) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


class _Clock:
    """Strictly increasing receive timestamps, so hooks without a timestamp keep order."""

    def __init__(self) -> None:
        self._last = datetime(1970, 1, 1, tzinfo=UTC)
        self._lock = threading.Lock()

    def now(self) -> datetime:
        with self._lock:
            t = datetime.now(UTC)
            if t <= self._last:
                t = self._last + timedelta(microseconds=1)
            self._last = t
            return t


CLOCK = _Clock()


@dataclass
class PreparedHook:
    event: str
    session_id: str
    received_at: datetime
    cwd: str | None
    span: PreparedSpan | None = None
    endpoint: EndpointRecord | None = None
    extra: dict[str, Any] | None = None  # for ingest_extra (unknown events, Stop)
    extra_id: str | None = None
    ended: bool = False
    reported_cost: float | None = None
    known: bool = True


def _timestamp(payload: dict[str, Any]) -> datetime:
    ts = payload.get("timestamp")
    if isinstance(ts, str):
        try:
            parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            pass
    return CLOCK.now()


def _file_path(tool_input: Any) -> str | None:
    if isinstance(tool_input, dict):
        for key in ("file_path", "notebook_path", "path"):
            if isinstance(tool_input.get(key), str):
                return tool_input[key]
    return None


def prepare_hook(payload: Any, *, expires_at: datetime | None) -> PreparedHook:
    """Validate and map one hook payload. Raises ``IngestError`` (HTTP 400) when invalid."""
    if not isinstance(payload, dict):
        raise IngestError("hook payload must be a JSON object")
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise IngestError("hook payload is missing session_id")
    event = payload.get("hook_event_name")
    if not isinstance(event, str) or not event.strip():
        raise IngestError("hook payload is missing hook_event_name")

    clean, _ = redact_value(payload)
    received = _timestamp(clean)
    cwd = clean.get("cwd") if isinstance(clean.get("cwd"), str) else None
    event_id = clean.get("telltale_event_id")
    hook = PreparedHook(event=event, session_id=session_id, received_at=received, cwd=cwd)

    if event not in KNOWN_EVENTS:
        hook.known = False
        hook.extra = clean
        hook.extra_id = "hx_" + _hex(
            str(event_id) if event_id else json.dumps(clean, sort_keys=True), 16
        )
        return hook
    if event == "SessionStart":
        return hook
    if event == "Stop":
        hook.ended = True
        cost = clean.get("total_cost_usd", clean.get("cost_usd"))
        if isinstance(cost, int | float) and cost >= 0:
            hook.reported_cost = float(cost)
        hook.extra = {k: v for k, v in clean.items() if k != "session_id"}
        hook.extra_id = "hx_" + _hex(
            str(event_id) if event_id else json.dumps(clean, sort_keys=True), 16
        )
        return hook

    tool_name = clean.get("tool_name") if isinstance(clean.get("tool_name"), str) else None
    tool_use_id = clean.get("tool_use_id") if isinstance(clean.get("tool_use_id"), str) else None
    trace_id = _hex(f"claude-code|{session_id}", 32)
    if event_id:
        span_id = _hex(f"cc|{event_id}", 16)
    elif tool_use_id:
        span_id = _hex(f"cc|{session_id}|{event}|{tool_use_id}", 16)
    else:
        span_id = _hex("cc|" + json.dumps(clean, sort_keys=True), 16)
    parent = None
    attributes: dict[str, Any] = {TELLTALE_AGENT: CLAUDE_CODE_AGENT}
    if cwd:
        attributes[TELLTALE_WORKSPACE] = cwd
    if tool_use_id:
        attributes[GEN_AI_TOOL_CALL_ID] = tool_use_id

    if event == "UserPromptSubmit":
        event_type = EventType.USER_INPUT
        input_text, output_text = as_text(clean.get("prompt")), None
    elif event == "PreToolUse":
        event_type = event_type_for_tool(tool_name)
        input_text, output_text = as_text(clean.get("tool_input")), None
    else:  # PostToolUse
        event_type = EventType.TOOL_RESULT
        input_text = as_text(clean.get("tool_input"))
        output_text = as_text(clean.get("tool_response"))
        if tool_use_id:
            parent = _hex(f"cc|{session_id}|PreToolUse|{tool_use_id}", 16)
    path = _file_path(clean.get("tool_input"))
    if path:
        attributes[TELLTALE_FILE_PATH] = path

    endpoint = claude_code_endpoint(tool_name) if tool_name else None
    payload_rec = build_payload(input_text, output_text, truncated=False, expires_at=expires_at)
    extra = {k: v for k, v in clean.items() if k not in _CONTENT_KEYS}
    span = SpanRecord(
        span_id=span_id,
        trace_id=trace_id,
        parent_span_id=parent,
        session_id=session_id,
        endpoint_id=endpoint.endpoint_id if endpoint else None,
        event_type=event_type,
        name=f"{event} {tool_name}" if tool_name else event,
        provider="anthropic",
        tool_name=tool_name,
        capture_layer=CaptureLayer.L4,
        status="ok",
        payload_hash=payload_rec.payload_hash if payload_rec else None,
        started_at=received,
        attributes=attributes,
    )
    hook.span = PreparedSpan(
        span=span,
        payload=payload_rec,
        extra=extra,
        ended_at=received,
        repo_id=posixpath.basename(cwd.rstrip("/")) if cwd else None,
        agent=CLAUDE_CODE_AGENT,
        session_source=SESSION_SOURCE,
        endpoint_ref=span.endpoint_id,
        event_type_final=True,
    )
    hook.endpoint = endpoint
    return hook
