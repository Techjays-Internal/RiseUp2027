import json

import pytest

from support_resolver.trace.pricing import cost_usd
from support_resolver.trace.tracer import Tracer


def test_cost_sonnet():
    # 1M input at $2 + 1M output at $10
    assert cost_usd("claude/sonnet", 1_000_000, 1_000_000) == pytest.approx(12.0)
    assert cost_usd("claude", 1000, 0) == pytest.approx(0.002)


def test_cost_direct_api_model_ids():
    # The no-SubAPI fallback uses direct model IDs; they must be priced so the cost cap applies.
    assert cost_usd("claude-sonnet-5-5", 1_000_000, 1_000_000) == pytest.approx(12.0)
    assert cost_usd("claude-haiku-5-5", 1_000_000, 0) == pytest.approx(0.10)
    assert cost_usd("claude-opus-5-5", 0, 1_000_000) == pytest.approx(20.0)


def test_cost_unknown_model_none():
    assert cost_usd("mystery-model", 10, 10) is None


def test_tracer_writes_jsonl_and_totals(tmp_path):
    t = Tracer("run-1", tmp_path, model="claude/sonnet")
    t.event("model_call", step=1, latency_ms=100, prompt_tokens=1000, completion_tokens=100)
    t.event("tool_call", step=1, name="get_order", args={"order_id": "O-1"}, result={}, latency_ms=5)
    t.event("model_call", step=2, latency_ms=200, prompt_tokens=2000, completion_tokens=50)

    lines = (tmp_path / "run-1.jsonl").read_text().splitlines()
    assert [json.loads(line)["type"] for line in lines] == ["model_call", "tool_call", "model_call"]
    assert all("ts" in json.loads(line) for line in lines)

    tot = t.totals()
    assert tot["prompt_tokens"] == 3000
    assert tot["completion_tokens"] == 150
    assert tot["model_calls"] == 2
    assert tot["tool_calls"] == 1
    assert tot["latency_ms"] == 305
    assert tot["cost_usd"] == pytest.approx(3000 * 2 / 1e6 + 150 * 10 / 1e6)


def test_model_call_event_gets_cost(tmp_path):
    t = Tracer("run-2", tmp_path, model="claude/haiku")
    t.event("model_call", step=1, latency_ms=1, prompt_tokens=1_000_000, completion_tokens=0)
    line = json.loads((tmp_path / "run-2.jsonl").read_text())
    assert line["cost_usd"] == pytest.approx(0.10)


def test_tracer_records_tool_names(tmp_path):
    t = Tracer("r3", tmp_path)
    t.event("tool_call", step=1, name="get_order", args={}, result={}, latency_ms=1)
    t.event("tool_call", step=2, name="send_reply", args={}, result={}, latency_ms=1)
    assert t.tool_names == ["get_order", "send_reply"]


def test_show_prints_resume_line_for_resumed_segment():
    from support_resolver.trace.show import format_event
    e = {"type": "run_start", "model": "m", "ticket": {"from": "a@example.com"}, "thread_id": "t1",
         "resumed_from": "r1"}
    out = format_event(e)
    assert "from=a@example.com" in out and "RESUME from=r1 thread=t1" in out
    assert "RESUME" not in format_event({"type": "run_start", "model": "m", "ticket": {"from": "a@example.com"}})


def test_show_prints_chat_turn_instead_of_ticket():
    from support_resolver.trace.show import format_event
    line = format_event({"type": "run_start", "model": "m", "chat_turn": "can you cancel order O-1026?",
                         "customer": "a@example.com", "thread_id": "web-1"})
    assert "from=a@example.com" in line and 'turn="can you cancel order O-1026?"' in line
    assert "subject" not in line
