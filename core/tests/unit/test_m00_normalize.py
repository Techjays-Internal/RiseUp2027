"""Shared attribute normalisation (core contract for M01 and M03, DECISIONS.md M00-C13)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_core.normalize import (
    derive_event_type,
    event_type_for_tool,
    normalize_attributes,
    otlp_attributes,
    parse_json_attr,
)
from telltale_core.schema import EventType

OTLP = Path(__file__).resolve().parents[3] / "fixtures" / "otlp"


def _spans(name: str) -> list[dict]:
    doc = json.loads((OTLP / f"{name}.json").read_text())
    return [
        {"name": sp["name"], "attrs": otlp_attributes(sp["attributes"])}
        for rs in doc["resourceSpans"]
        for ss in rs["scopeSpans"]
        for sp in ss["spans"]
    ]


def test_openinference_and_openllmetry_map_to_same_keys() -> None:
    oi = {
        "openinference.span.kind": "LLM",
        "llm.provider": "anthropic",
        "llm.model_name": "claude-sonnet",
        "llm.token_count.prompt": 812,
        "llm.token_count.completion": "96",
        "input.value": "hello",
        "output.value": "hi",
    }
    oll = {
        "traceloop.span.kind": "task",
        "gen_ai.system": "Anthropic",
        "gen_ai.request.model": "claude-sonnet",
        "gen_ai.usage.prompt_tokens": 812,
        "gen_ai.usage.completion_tokens": 96,
        "gen_ai.prompt.0.content": "hello",
        "gen_ai.completion.0.content": "hi",
    }
    a, _ = normalize_attributes(oi)
    b, _ = normalize_attributes(oll)
    keys = [
        "gen_ai.provider.name",
        "gen_ai.request.model",
        "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens",
        "telltale.input",
        "telltale.output",
    ]
    assert {k: a[k] for k in keys} == {k: b[k] for k in keys}
    assert a["gen_ai.provider.name"] == "anthropic" and a["gen_ai.usage.output_tokens"] == 96


def test_canonical_keys_win_and_unknowns_go_to_extra() -> None:
    canonical, extra = normalize_attributes(
        {"gen_ai.request.model": "real", "llm.model_name": "alias", "custom.flag": True}
    )
    assert canonical["gen_ai.request.model"] == "real"
    assert extra == {"custom.flag": True}


def test_multi_message_prompts_joined_in_order() -> None:
    canonical, _ = normalize_attributes(
        {"gen_ai.prompt.1.content": "second", "gen_ai.prompt.0.content": "first"}
    )
    assert canonical["telltale.input"] == "first\nsecond"


def test_bad_token_value_moves_to_extra() -> None:
    canonical, extra = normalize_attributes({"llm.token_count.prompt": "many"})
    assert "gen_ai.usage.input_tokens" not in canonical
    assert extra["gen_ai.usage.input_tokens"] == "many"


@pytest.mark.parametrize(
    ("fixture", "span_name", "expected"),
    [
        ("clean_session", "ChatAnthropic", EventType.LLM_CALL),
        ("clean_session", "search_orders", EventType.TOOL_CALL),
        ("clean_session", "support-agent", EventType.HANDOFF),
        ("destructive", "shell.tool", EventType.SHELL),
        ("destructive", "anthropic.chat", EventType.LLM_CALL),
        ("injection", "fetch_url", EventType.NETWORK),
        ("injection", "http_post", EventType.NETWORK),
        ("test_tamper", "write_file", EventType.FILE_WRITE),
        ("loop", "read_file", EventType.FILE_READ),
    ],
)
def test_event_types_for_fixtures(fixture: str, span_name: str, expected: EventType) -> None:
    span = next(s for s in _spans(fixture) if s["name"] == span_name)
    assert derive_event_type(span["attrs"]) == expected


def test_manifest_kind_takes_priority() -> None:
    attrs = {"telltale.event.type": "tool_call", "gen_ai.tool.name": "bash"}
    assert derive_event_type(attrs, endpoint_kind="shell") == EventType.SHELL
    assert derive_event_type({}, endpoint_kind="file", endpoint_position="inlet") == (
        EventType.FILE_READ
    )
    assert derive_event_type({"telltale.event.type": "bogus", "gen_ai.tool.name": "Bash"}) == (
        EventType.SHELL
    )


@pytest.mark.parametrize(
    ("tool", "expected"),
    [
        ("Bash", EventType.SHELL),
        ("Edit", EventType.FILE_WRITE),
        ("Write", EventType.FILE_WRITE),
        ("Read", EventType.FILE_READ),
        ("WebFetch", EventType.NETWORK),
        ("search_orders", EventType.TOOL_CALL),
        (None, EventType.TOOL_CALL),
    ],
)
def test_tool_name_rules_include_claude_code(tool: str | None, expected: EventType) -> None:
    assert event_type_for_tool(tool) == expected


def test_otlp_attribute_decoding() -> None:
    attrs = otlp_attributes(
        [
            {"key": "s", "value": {"stringValue": "x"}},
            {"key": "i", "value": {"intValue": "42"}},
            {"key": "b", "value": {"boolValue": True}},
            {"key": "a", "value": {"arrayValue": {"values": [{"stringValue": "y"}]}}},
        ]
    )
    assert attrs == {"s": "x", "i": 42, "b": True, "a": ["y"]}
    assert parse_json_attr('[{"type": "aws_access_key"}]') == [{"type": "aws_access_key"}]
    assert parse_json_attr("not json") == "not json"
