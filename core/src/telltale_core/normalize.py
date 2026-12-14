"""Attribute normalisation shared by the SDK (M01) and ingest (M03).

Maps OpenInference and OpenLLMetry attribute variants onto ``telltale_core.schema`` names and
derives a span's ``EventType``. One table, so SDK spans and ingested spans always agree
(DECISIONS.md M00-C13). Extend additively when a new instrumentor is supported.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from telltale_core.schema import (
    GEN_AI_CONVERSATION_ID,
    GEN_AI_OPERATION_NAME,
    GEN_AI_PROVIDER_NAME,
    GEN_AI_REQUEST_MODEL,
    GEN_AI_RESPONSE_MODEL,
    GEN_AI_TOOL_NAME,
    GEN_AI_USAGE_INPUT_TOKENS,
    GEN_AI_USAGE_OUTPUT_TOKENS,
    TELLTALE_EVENT_TYPE,
    TELLTALE_INPUT,
    TELLTALE_OUTPUT,
    TELLTALE_USAGE_CACHE_READ,
    TELLTALE_USAGE_CACHE_WRITE,
    EndpointKind,
    EventType,
    Position,
)

# Variant key -> canonical key. Canonical keys already present always win.
ATTRIBUTE_ALIASES: dict[str, str] = {
    # OpenInference
    "llm.model_name": GEN_AI_REQUEST_MODEL,
    "llm.provider": GEN_AI_PROVIDER_NAME,
    "llm.system": GEN_AI_PROVIDER_NAME,
    "llm.token_count.prompt": GEN_AI_USAGE_INPUT_TOKENS,
    "llm.token_count.completion": GEN_AI_USAGE_OUTPUT_TOKENS,
    "llm.token_count.prompt_details.cache_read": TELLTALE_USAGE_CACHE_READ,
    "llm.token_count.prompt_details.cache_write": TELLTALE_USAGE_CACHE_WRITE,
    "input.value": TELLTALE_INPUT,
    "output.value": TELLTALE_OUTPUT,
    "tool.name": GEN_AI_TOOL_NAME,
    "session.id": GEN_AI_CONVERSATION_ID,
    # OpenLLMetry (Traceloop) and older GenAI conventions
    "gen_ai.system": GEN_AI_PROVIDER_NAME,
    "gen_ai.usage.prompt_tokens": GEN_AI_USAGE_INPUT_TOKENS,
    "gen_ai.usage.completion_tokens": GEN_AI_USAGE_OUTPUT_TOKENS,
    "gen_ai.usage.cache_read_input_tokens": TELLTALE_USAGE_CACHE_READ,
    "gen_ai.usage.cache_creation_input_tokens": TELLTALE_USAGE_CACHE_WRITE,
    "traceloop.entity.input": TELLTALE_INPUT,
    "traceloop.entity.output": TELLTALE_OUTPUT,
}

_PROMPT_RE = re.compile(r"^gen_ai\.prompt\.(\d+)\.content$")
_COMPLETION_RE = re.compile(r"^gen_ai\.completion\.(\d+)\.content$")
_INT_KEYS = {
    GEN_AI_USAGE_INPUT_TOKENS,
    GEN_AI_USAGE_OUTPUT_TOKENS,
    TELLTALE_USAGE_CACHE_READ,
    TELLTALE_USAGE_CACHE_WRITE,
}


def normalize_attributes(attrs: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return ``(canonical, extra)``: canonical schema attributes and everything unmapped.

    Indexed OpenLLMetry prompts/completions are joined in index order; provider names are
    lower-cased; token counts become ints. A canonical key already set is never overwritten.
    """
    canonical: dict[str, Any] = {}
    extra: dict[str, Any] = {}
    prompts: dict[int, str] = {}
    completions: dict[int, str] = {}

    for key, value in attrs.items():
        if key.startswith(("gen_ai.", "telltale.")) and key not in ATTRIBUTE_ALIASES:
            if m := _PROMPT_RE.match(key):
                prompts[int(m.group(1))] = str(value)
            elif m := _COMPLETION_RE.match(key):
                completions[int(m.group(1))] = str(value)
            else:
                canonical[key] = value
    for key, value in attrs.items():
        target = ATTRIBUTE_ALIASES.get(key)
        if target is not None:
            canonical.setdefault(target, value)
        elif not key.startswith(("gen_ai.", "telltale.")):
            extra[key] = value

    if prompts:
        canonical.setdefault(TELLTALE_INPUT, "\n".join(prompts[i] for i in sorted(prompts)))
    if completions:
        canonical.setdefault(
            TELLTALE_OUTPUT, "\n".join(completions[i] for i in sorted(completions))
        )
    if TELLTALE_INPUT in canonical and _span_kind(attrs) == "tool":
        tool = attrs.get("traceloop.entity.name")
        if tool:
            canonical.setdefault(GEN_AI_TOOL_NAME, tool)
    if GEN_AI_PROVIDER_NAME in canonical and isinstance(canonical[GEN_AI_PROVIDER_NAME], str):
        canonical[GEN_AI_PROVIDER_NAME] = canonical[GEN_AI_PROVIDER_NAME].lower()
    if GEN_AI_REQUEST_MODEL in canonical:
        canonical.setdefault(GEN_AI_RESPONSE_MODEL, canonical[GEN_AI_REQUEST_MODEL])
    for key in _INT_KEYS & canonical.keys():
        try:
            canonical[key] = int(canonical[key])
        except (TypeError, ValueError):
            extra[key] = canonical.pop(key)
    return canonical, extra


# --- event type ---------------------------------------------------------------------------

_KIND_EVENTS: dict[EndpointKind, EventType] = {
    EndpointKind.LLM: EventType.LLM_CALL,
    EndpointKind.TOOL: EventType.TOOL_CALL,
    EndpointKind.SHELL: EventType.SHELL,
    EndpointKind.FILE: EventType.FILE_WRITE,
    EndpointKind.NETWORK: EventType.NETWORK,
    EndpointKind.HANDOFF: EventType.HANDOFF,
}

# Tool-name rules (lower-cased, matched as whole words or exact names). Claude Code tool names
# are included so hook ingest (M03-T05) uses the same table.
TOOL_NAME_RULES: tuple[tuple[re.Pattern[str], EventType], ...] = (
    (
        re.compile(r"^(bash|shell|sh|terminal|run_command|run_shell|exec|execute_command)$"),
        EventType.SHELL,
    ),
    (
        re.compile(
            r"^(edit|multiedit|write|notebookedit|write_file|edit_file|create_file|"
            r"apply_patch|save_file)$"
        ),
        EventType.FILE_WRITE,
    ),
    (re.compile(r"^(read|read_file|open_file|cat|grep|glob|ls|list_files)$"), EventType.FILE_READ),
    (
        re.compile(
            r"^(webfetch|websearch|fetch|fetch_url|http_get|http_post|http_request|"
            r"request|browse|web_search|search_web|curl)$"
        ),
        EventType.NETWORK,
    ),
)


def event_type_for_tool(tool_name: str | None) -> EventType:
    """Classify a tool by name; unknown tools are ``tool_call``."""
    if tool_name:
        name = tool_name.strip().lower()
        for pattern, event in TOOL_NAME_RULES:
            if pattern.match(name):
                return event
    return EventType.TOOL_CALL


def _span_kind(attrs: Mapping[str, Any]) -> str | None:
    oi = attrs.get("openinference.span.kind")
    if oi:
        return {
            "LLM": "llm",
            "TOOL": "tool",
            "AGENT": "agent",
            "CHAIN": "agent",
            "RETRIEVER": "tool",
            "EMBEDDING": "llm",
        }.get(str(oi).upper())
    tl = attrs.get("traceloop.span.kind")
    if tl:
        return {"tool": "tool", "workflow": "agent", "agent": "agent", "task": "agent"}.get(
            str(tl).lower()
        )
    op = attrs.get(GEN_AI_OPERATION_NAME)
    if op:
        return {
            "chat": "llm",
            "text_completion": "llm",
            "generate_content": "llm",
            "embeddings": "llm",
            "execute_tool": "tool",
            "invoke_agent": "agent",
            "create_agent": "agent",
        }.get(str(op).lower())
    if attrs.get("gen_ai.system") or attrs.get(GEN_AI_REQUEST_MODEL) or attrs.get("llm.model_name"):
        return "llm"
    return None


def derive_event_type(
    attrs: Mapping[str, Any],
    endpoint_kind: EndpointKind | str | None = None,
    endpoint_position: Position | str | None = None,
) -> EventType:
    """Event type in priority order (DECISIONS.md M03-Q2):

    1. the manifest endpoint's kind (file inlets are ``file_read``),
    2. an explicit ``telltale.event.type``,
    3. the instrumentor's span kind (LLM → ``llm_call``, agent/chain/workflow → ``handoff``),
    4. tool-name rules for tool spans, else ``tool_call``.
    """
    if endpoint_kind:
        kind = EndpointKind(endpoint_kind)
        if kind is EndpointKind.FILE and endpoint_position == Position.INLET:
            return EventType.FILE_READ
        return _KIND_EVENTS[kind]
    explicit = attrs.get(TELLTALE_EVENT_TYPE)
    if explicit:
        try:
            return EventType(str(explicit))
        except ValueError:
            pass
    kind = _span_kind(attrs)
    if kind == "llm":
        return EventType.LLM_CALL
    if kind == "agent":
        return EventType.HANDOFF
    tool = (
        attrs.get(GEN_AI_TOOL_NAME) or attrs.get("tool.name") or attrs.get("traceloop.entity.name")
    )
    return event_type_for_tool(str(tool) if tool else None)


def otlp_attributes(otlp_attrs: list[dict[str, Any]]) -> dict[str, Any]:
    """Decode an OTLP JSON attribute list (``[{key, value: {stringValue: ...}}]``) to a dict."""
    out: dict[str, Any] = {}
    for item in otlp_attrs or []:
        out[item["key"]] = _any_value(item.get("value", {}))
    return out


def _any_value(v: Mapping[str, Any]) -> Any:
    if "stringValue" in v:
        return v["stringValue"]
    if "intValue" in v:
        return int(v["intValue"])
    if "doubleValue" in v:
        return float(v["doubleValue"])
    if "boolValue" in v:
        return bool(v["boolValue"])
    if "arrayValue" in v:
        return [_any_value(x) for x in v["arrayValue"].get("values", [])]
    if "kvlistValue" in v:
        return {
            kv["key"]: _any_value(kv.get("value", {})) for kv in v["kvlistValue"].get("values", [])
        }
    if "bytesValue" in v:
        return v["bytesValue"]
    return None


def parse_json_attr(value: Any) -> Any:
    """Decode attributes that carry JSON strings (e.g. ``telltale.redactions``)."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value
