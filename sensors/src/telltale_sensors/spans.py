"""Small helpers that read facts off spans and contexts (agent, tool, step, tokens, names)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from telltale_core.models import SensorContext, SpanRecord
from telltale_core.schema import (
    GEN_AI_TOOL_NAME,
    SERVICE_NAME,
    TELLTALE_AGENT,
    TELLTALE_WORKSPACE,
    EventType,
)

NAME_SEP = " › "

# Spans that are agent *actions* (used for loop detection and step counting). Model calls,
# tool results, handoffs and user input are not actions.
ACTION_EVENTS: frozenset[EventType] = frozenset(
    {
        EventType.TOOL_CALL,
        EventType.SHELL,
        EventType.FILE_WRITE,
        EventType.FILE_READ,
        EventType.NETWORK,
    }
)

_EVENT_DEFAULT_NAMES: dict[EventType, str] = {
    EventType.LLM_CALL: "llm",
    EventType.SHELL: "shell",
    EventType.FILE_WRITE: "file_write",
    EventType.FILE_READ: "file_read",
    EventType.NETWORK: "network",
    EventType.HANDOFF: "handoff",
    EventType.USER_INPUT: "user_input",
    EventType.TOOL_CALL: "tool",
    EventType.TOOL_RESULT: "tool_result",
}


def agent_of(span: SpanRecord, ctx: SensorContext | None = None) -> str:
    attrs = span.attributes
    agent = attrs.get(TELLTALE_AGENT) or attrs.get(SERVICE_NAME)
    if not agent and ctx is not None and ctx.endpoint is not None:
        agent = ctx.endpoint.repo_id
    return str(agent) if agent else "unknown"


def tool_of(span: SpanRecord) -> str | None:
    return span.tool_name or span.attributes.get(GEN_AI_TOOL_NAME) or None


def endpoint_name(ctx: SensorContext) -> str:
    """The endpoint's human name: manifest name, else a runtime name ``<agent> › <tool>``."""
    if ctx.endpoint is not None and ctx.endpoint.name:
        return ctx.endpoint.name
    span = ctx.span
    leaf = tool_of(span) or _EVENT_DEFAULT_NAMES.get(span.event_type, str(span.event_type))
    return f"{agent_of(span, ctx)}{NAME_SEP}{leaf}"


def token_counts(span: SpanRecord) -> dict[str, int] | None:
    """Token fields present on the span, or None when it carries no token data at all."""
    fields = {
        "input": span.input_tokens,
        "output": span.output_tokens,
        "cache_read": span.cache_read,
        "cache_write": span.cache_write,
    }
    present = {k: int(v) for k, v in fields.items() if v is not None}
    return present or None


def workspace_of(ctx: SensorContext, repo_root: str | None = None) -> str | None:
    """Workspace root (DECISIONS.md M04-Q3): context → span attribute → session cwd → repo root."""
    if ctx.workspace_root:
        return ctx.workspace_root
    for span in [ctx.span, *reversed(ctx.recent_spans)]:
        ws = span.attributes.get(TELLTALE_WORKSPACE)
        if ws:
            return str(ws)
    for span in [ctx.span, *reversed(ctx.recent_spans)]:
        cwd = span.attributes.get("process.working_directory") or span.attributes.get("cwd")
        if cwd:
            return str(cwd)
    return repo_root


def _squash(value: Any) -> Any:
    """Collapse whitespace in string leaves (``npm  test`` == ``npm test``, H01-T02)."""
    if isinstance(value, str):
        return " ".join(value.split())
    if isinstance(value, dict):
        return {k: _squash(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_squash(v) for v in value]
    return value


def args_hash(tool: str | None, args: Any) -> str:
    """Stable hash of a tool name and its arguments (JSON args are canonicalised, whitespace
    inside string values collapsed)."""
    text = args if isinstance(args, str) else json.dumps(args, sort_keys=True, default=str)
    if isinstance(text, str):
        try:
            parsed = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            parsed = None
        if isinstance(parsed, dict | list):
            text = json.dumps(_squash(parsed), sort_keys=True, separators=(",", ":"))
        else:
            text = " ".join(text.split())
    digest = hashlib.sha256(f"{tool}\x00{text}".encode("utf-8", "surrogatepass")).hexdigest()
    return digest[:16]


def short_hash(*parts: object, n: int = 12) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode("utf-8", "surrogatepass")).hexdigest()[
        :n
    ]
