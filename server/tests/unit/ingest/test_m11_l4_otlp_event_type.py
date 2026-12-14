"""M11 fix (orchestrator-approved): OTLP spans with capture layer L4 get their event type.

Before the fix, every L4 span skipped ``finalize_event_type`` (meant only for hook spans,
which arrive with a final type) and stayed ``tool_call``.
"""

from __future__ import annotations

import json

from telltale_core.schema import EventType


def test_M11_L4_otlp_llm_span_is_llm_call(service, storage, h):
    """An L4 (Claude Code) OTLP chat span is stored as llm_call, with tokens."""
    attrs = h.llm_attrs("cc-l4", model="claude-sonnet-4-5", layer="L4")
    attrs["gen_ai.provider.name"] = "anthropic"
    doc = h.otlp_doc([h.otlp_span("1" * 16, attrs, name="claude_code.api_request")])
    service.ingest_otlp_sync(json.dumps(doc).encode(), "application/json")
    span = storage.get_span("1" * 16)
    assert span.event_type is EventType.LLM_CALL
    assert span.capture_layer.value == "L4"
    assert (span.input_tokens, span.output_tokens) == (100, 10)


def test_M11_L4_explicit_event_type_attribute_honoured(service, storage, h):
    """An explicit telltale.event.type on an L4 OTLP span wins (M03-Q2 order)."""
    attrs = {"gen_ai.conversation.id": "cc-l4", "telltale.capture.layer": "L4"}
    attrs["telltale.event.type"] = "llm_call"
    doc = h.otlp_doc([h.otlp_span("2" * 16, attrs, name="assistant message")])
    service.ingest_otlp_sync(json.dumps(doc).encode(), "application/json")
    assert storage.get_span("2" * 16).event_type is EventType.LLM_CALL


def test_M11_L4_hook_spans_keep_their_hook_type(service, storage, h):
    """Hook spans (also L4) keep the type set by the hook mapping (not re-derived)."""
    hooks = h.load_fixture("claude_code_hooks.json")
    service.ingest_hooks_sync(hooks)
    rows = storage.query("SELECT tool_name, event_type FROM spans WHERE tool_name = 'Bash'")
    # PreToolUse -> shell, PostToolUse -> tool_result (hook mapping), never re-derived.
    assert sorted(r["event_type"] for r in rows) == ["shell", "shell", "tool_result", "tool_result"]
