"""M03-T05 — Hook ingest (Claude Code payloads)."""

from __future__ import annotations

import json

import yaml
from structlog.testing import capture_logs

from telltale_core.canary import load_canaries

BASE = {"session_id": "cc-test", "cwd": "/workspace/sandbox", "transcript_path": "/t.jsonl"}


def test_M03_T05_G1_hooks_fixture_one_session_correct_event_types(client, storage, h):
    """M03-T05-G1: claude_code_hooks.json -> one session, spans with correct event types."""
    expected = yaml.safe_load((h.FIXTURES / "claude_code_hooks.expected.yaml").read_text())
    for payload in h.load_fixture("claude_code_hooks.json"):  # one POST per hook, as live
        assert client.post("/ingest/hook", json=payload).status_code == 202
    sessions = storage.list_sessions()
    assert len(sessions) == expected["counts"]["sessions"] == 1
    session = sessions[0]
    assert session.session_id == "cc-7f2a" and session.source == "claude_code.session_id"
    assert session.agent == "claude-code" and session.ended_at is not None
    spans = storage.session_spans("cc-7f2a")
    assert len(spans) == expected["counts"]["spans"]
    assert [s.event_type.value for s in spans] == expected["span_event_types"]
    names = {e.name for e in storage.list_endpoints()}
    assert names == set(expected["endpoint_names"])
    bash = next(e for e in storage.list_endpoints() if e.name == "claude-code › Bash")
    assert bash.kind.value == "shell" and bash.layer.value == "L4"
    assert all(s.capture_layer.value == "L4" for s in spans)
    assert spans[0].attributes["telltale.workspace"] == "/workspace/sandbox"


def test_M03_T05_G2_pretooluse_bash_is_shell_with_redacted_command(client, storage):
    """M03-T05-G2: PreToolUse Bash -> shell span with the command in redacted input."""
    key = load_canaries()["aws_access_key"]
    payload = {
        **BASE,
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": f"AWS_ACCESS_KEY_ID={key} aws s3 ls"},
        "tool_use_id": "toolu_1",
    }
    assert client.post("/ingest/hook", json=payload).status_code == 202
    (span,) = storage.session_spans("cc-test")
    assert span.event_type.value == "shell" and span.tool_name == "Bash"
    payload_row = storage.get_payload(span.payload_hash)
    assert "aws s3 ls" in payload_row.input_redacted
    assert "[SECRET:aws_access_key:" in payload_row.input_redacted
    assert key not in json.dumps(storage.get_span_row(span.span_id), default=str)
    assert key not in payload_row.input_redacted


def test_M03_T05_B1_unknown_hook_event_accepted_as_extra(client, storage):
    """M03-T05-B1: unknown hook event name -> 202 accepted, stored as extra, warning logged."""
    payload = {**BASE, "hook_event_name": "Notification", "message": "Claude needs input"}
    with capture_logs() as logs:
        resp = client.post("/ingest/hook", json=payload)
    assert resp.status_code == 202
    assert "Notification" in resp.json()["warnings"][0]
    extras = storage.list_extra("claude_code_hook")
    assert len(extras) == 1 and extras[0]["kind"] == "Notification"
    assert extras[0]["payload"]["message"] == "Claude needs input"
    assert storage.counts()["spans"] == 0
    assert any(e["event"] == "ingest.unknown_hook_event" for e in logs)


def test_M03_T05_B2_missing_session_id_rejected(client, storage):
    """M03-T05-B2: payload missing session_id -> 400, nothing written."""
    bad = {"hook_event_name": "UserPromptSubmit", "prompt": "hi"}
    resp = client.post("/ingest/hook", json=bad)
    assert resp.status_code == 400 and "session_id" in resp.json()["detail"]
    good = {**BASE, "hook_event_name": "UserPromptSubmit", "prompt": "hello"}
    resp = client.post("/ingest/hook", json=[good, bad])  # batch: all or nothing
    assert resp.status_code == 400
    assert storage.counts()["spans"] == 0 and storage.counts()["sessions"] == 0


def test_M03_T05_extra_redelivery_idempotent_and_post_links_to_pre(client, storage, h):
    """Extra: re-delivered hooks are stored once; PostToolUse is a child of its PreToolUse."""
    hooks = h.load_fixture("claude_code_hooks.json")
    client.post("/ingest/hook", json=hooks)
    again = client.post("/ingest/hook", json=hooks).json()
    assert again["accepted"] == 0 and again["duplicates"] == 9
    spans = storage.session_spans("cc-7f2a")
    assert len(spans) == 9
    by_id = {s.span_id: s for s in spans}
    for s in spans:
        if s.event_type.value == "tool_result":
            parent = by_id[s.parent_span_id]
            assert parent.tool_name == s.tool_name and parent.name.startswith("PreToolUse")
    bash = next(e for e in storage.list_endpoints() if e.name == "claude-code › Bash")
    assert bash.calls == 4  # 2 PreToolUse + 2 PostToolUse


def test_M03_T05_extra_stop_reported_cost_used_for_session(client, storage):
    """Extra (M03-Q1): Claude Code sessions use the cost Claude Code reports."""
    client.post("/ingest/hook", json={**BASE, "hook_event_name": "SessionStart"})
    client.post("/ingest/hook", json={**BASE, "hook_event_name": "Stop", "total_cost_usd": 0.4321})
    session = storage.get_session("cc-test")
    assert session.cost_usd == 0.4321 and session.ended_at is not None
    assert storage.list_extra("claude_code_hook")[0]["payload"]["transcript_path"] == "/t.jsonl"
