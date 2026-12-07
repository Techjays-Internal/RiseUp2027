"""Claude Code transcript reader (M11-T03).

On ``Stop`` the hook reads the session transcript (``transcript_path``, JSON lines) from the
offset it stopped at last time, extracts the assistant's text messages and sends them as
``llm_call`` output spans (OTLP JSON to ``/ingest/otlp``) linked to the Claude Code session,
for the self-admitted-error sensor (M06).

- Only complete lines are consumed; the offset (per session, in ``<spool>/offsets/``) moves
  to the end of the last complete line, so a line being written is read next time.
- At most ``max_bytes`` are read per call; a large transcript is read over several calls.
- Entry types other than ``assistant`` (user, system, attachment, summary, ...) and
  assistant entries without text (tool_use / thinking only) are skipped. Unparseable lines
  are counted and skipped.
- The transcript can lag behind ``Stop`` (hooks reference: use ``last_assistant_message``).
  When the Stop payload's ``last_assistant_message`` isn't among the messages read, it is sent
  as its own span and remembered, and the same text read from the transcript later is skipped.
- Span IDs are derived from the session and the entry ``uuid``, so re-reading is idempotent.

Spans carry no token counts: tokens and cost come from Claude Code's own OpenTelemetry
(M11-T04, ``otel.py``), so the session rollup counts each request's tokens once.
Standard library only (runs inside ``telltale-hook``).
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_MAX_BYTES = 2 * 1024 * 1024
SESSION_SOURCE = "claude_code.session_id"
AGENT = "claude-code"


@dataclass
class AssistantMessage:
    uuid: str
    text: str
    timestamp: str | None = None
    model: str | None = None
    message_id: str | None = None
    request_id: str | None = None
    stop_reason: str | None = None
    is_sidechain: bool = False


@dataclass
class ReadResult:
    messages: list[AssistantMessage] = field(default_factory=list)
    skipped_types: dict[str, int] = field(default_factory=dict)
    bad_lines: int = 0
    offset: int = 0
    more: bool = False  # bytes left beyond max_bytes


def _hex(text: str, n: int) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:n]


def _text_of(message: Any) -> str:
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = [
        b["text"]
        for b in content
        if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)
    ]
    return "\n".join(p for p in parts if p)


def parse_entry(entry: Any) -> AssistantMessage | None:
    """An assistant text message from one transcript entry, else None."""
    if not isinstance(entry, dict) or entry.get("type") != "assistant":
        return None
    message = entry.get("message")
    if not isinstance(message, dict) or message.get("role", "assistant") != "assistant":
        return None
    text = _text_of(message)
    if not text.strip():
        return None
    uuid = entry.get("uuid") or message.get("id") or _hex(json.dumps(entry, sort_keys=True), 16)
    return AssistantMessage(
        uuid=str(uuid),
        text=text,
        timestamp=entry.get("timestamp") if isinstance(entry.get("timestamp"), str) else None,
        model=message.get("model") if isinstance(message.get("model"), str) else None,
        message_id=message.get("id") if isinstance(message.get("id"), str) else None,
        request_id=entry.get("requestId") if isinstance(entry.get("requestId"), str) else None,
        stop_reason=message.get("stop_reason"),
        is_sidechain=bool(entry.get("isSidechain")),
    )


def read_messages(path: str | Path, offset: int = 0, max_bytes: int = DEFAULT_MAX_BYTES):
    """Read complete lines from ``offset`` (up to ``max_bytes``). Raises OSError if missing."""
    result = ReadResult(offset=offset)
    with open(path, "rb") as fh:
        size = os.fstat(fh.fileno()).st_size
        if offset > size:  # file replaced or truncated: start again
            offset = 0
            result.offset = 0
        fh.seek(offset)
        consumed = 0
        while consumed < max_bytes:
            line = fh.readline()
            if not line or not line.endswith(b"\n"):
                break  # end of file, or a line still being written
            consumed += len(line)
            result.offset = offset + consumed
            stripped = line.strip()
            if not stripped:
                continue
            try:
                entry = json.loads(stripped)
            except ValueError:
                result.bad_lines += 1
                continue
            msg = parse_entry(entry)
            if msg is not None:
                result.messages.append(msg)
            else:
                kind = entry.get("type") if isinstance(entry, dict) else type(entry).__name__
                if kind != "assistant":
                    key = str(kind)
                    result.skipped_types[key] = result.skipped_types.get(key, 0) + 1
        result.more = result.offset < size
    return result


# --- offsets -------------------------------------------------------------------------------


def _state_path(offsets_dir: Path, session_id: str) -> Path:
    return offsets_dir / f"{_hex(session_id, 24)}.json"


def load_state(offsets_dir: Path, session_id: str) -> dict[str, Any]:
    try:
        data = json.loads(_state_path(offsets_dir, session_id).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(offsets_dir: Path, session_id: str, state: dict[str, Any]) -> None:
    offsets_dir.mkdir(parents=True, exist_ok=True)
    path = _state_path(offsets_dir, session_id)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, path)


# --- spans ---------------------------------------------------------------------------------


def _ns(ts: str | None, fallback_ns: int) -> int:
    if ts:
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            return int(dt.timestamp() * 1_000_000) * 1000
        except ValueError:
            pass
    return fallback_ns


def _attr(key: str, value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        v: dict[str, Any] = {"boolValue": value}
    elif isinstance(value, int):
        v = {"intValue": str(value)}
    else:
        v = {"stringValue": str(value)}
    return {"key": key, "value": v}


def trace_id_for(session_id: str) -> str:
    """Same trace ID as M03's hook spans for this session."""
    return _hex(f"claude-code|{session_id}", 32)


def message_span_id(session_id: str, uuid: str) -> str:
    return _hex(f"cc|{session_id}|assistant|{uuid}", 16)


def messages_to_otlp(
    session_id: str,
    messages: list[AssistantMessage],
    *,
    cwd: str | None = None,
    redact: Callable[[str], str] | None = None,
) -> dict[str, Any] | None:
    """OTLP JSON trace request with one ``llm_call`` span per assistant message."""
    if not messages:
        return None
    clean = redact or (lambda s: s)
    service = posixpath.basename(cwd.rstrip("/")) if cwd else AGENT
    now_ns = int(datetime.now(UTC).timestamp() * 1e9)
    spans = []
    for i, m in enumerate(messages):
        start = _ns(m.timestamp, now_ns + i * 1000)
        attrs = {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": "anthropic",
            "gen_ai.conversation.id": session_id,
            "telltale.session.source": SESSION_SOURCE,
            "telltale.event.type": "llm_call",
            "telltale.capture.layer": "L4",
            "telltale.agent": AGENT,
            "telltale.output": clean(m.text),
            "claude_code.capture": "transcript",
            "claude_code.transcript.uuid": m.uuid,
        }
        if cwd:
            attrs["telltale.workspace"] = cwd
        if m.model:
            attrs["gen_ai.response.model"] = m.model
        if m.request_id:
            attrs["claude_code.request_id"] = m.request_id
        if m.message_id:
            attrs["claude_code.message_id"] = m.message_id
        if m.stop_reason:
            attrs["claude_code.stop_reason"] = str(m.stop_reason)
        if m.is_sidechain:
            attrs["claude_code.sidechain"] = True
        spans.append(
            {
                "traceId": trace_id_for(session_id),
                "spanId": message_span_id(session_id, m.uuid),
                "parentSpanId": "",
                "name": "claude-code assistant message",
                "kind": 3,
                "startTimeUnixNano": str(start),
                "endTimeUnixNano": str(start),
                "attributes": [_attr(k, v) for k, v in attrs.items()],
                "status": {"code": 1},
            }
        )
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": [_attr("service.name", service)]},
                "scopeSpans": [{"scope": {"name": "telltale-claude-code"}, "spans": spans}],
            }
        ]
    }


def _text_hash(text: str) -> str:
    return _hex(text.strip(), 16)


def collect_stop_messages(
    payload: dict[str, Any],
    offsets_dir: Path,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    log: Callable[[str], None] = lambda _m: None,
) -> list[AssistantMessage]:
    """New assistant messages for this Stop; updates the per-session offset state."""
    session_id = str(payload.get("session_id") or "")
    if not session_id:
        return []
    state = load_state(offsets_dir, session_id)
    path = payload.get("transcript_path")
    messages: list[AssistantMessage] = []
    fallback: list[str] = list(state.get("fallback", []))
    if isinstance(path, str) and path:
        if state.get("path") not in (None, path):
            state = {"fallback": fallback}  # transcript moved: start the new file from 0
        try:
            res = read_messages(os.path.expanduser(path), int(state.get("offset", 0)), max_bytes)
        except OSError as exc:
            log(f"transcript: cannot read {path}: {exc.strerror or exc}")
        else:
            if res.bad_lines:
                log(f"transcript: skipped {res.bad_lines} unparseable line(s) in {path}")
            for m in res.messages:
                h = _text_hash(m.text)
                if h in fallback:  # already sent from last_assistant_message
                    fallback.remove(h)
                    continue
                messages.append(m)
            state["path"] = path
            state["offset"] = res.offset
    last = payload.get("last_assistant_message")
    if (
        payload.get("hook_event_name") == "Stop"
        and isinstance(last, str)
        and last.strip()
        and _text_hash(last) not in {_text_hash(m.text) for m in messages}
        and _text_hash(last) != state.get("last_sent")
    ):
        h = _text_hash(last)
        messages.append(
            AssistantMessage(
                uuid=f"last-{h}",
                text=last,
                timestamp=payload.get("timestamp"),
                stop_reason="end_turn",
            )
        )
        fallback = (fallback + [h])[-50:]
    if messages:
        state["last_sent"] = _text_hash(messages[-1].text)
    state["fallback"] = fallback
    try:
        save_state(offsets_dir, session_id, state)
    except OSError as exc:
        log(f"transcript: cannot save offset: {exc}")
    return messages


def stop_spans(
    payload: dict[str, Any],
    offsets_dir: Path,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    log: Callable[[str], None] = lambda _m: None,
) -> dict[str, Any] | None:
    """OTLP document for the assistant messages new since the last Stop (None if none)."""
    from telltale_core.patterns import redact

    messages = collect_stop_messages(payload, offsets_dir, max_bytes=max_bytes, log=log)
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    return messages_to_otlp(
        str(payload["session_id"]), messages, cwd=cwd, redact=lambda s: redact(s).text
    )
