import json

import pytest

from support_resolver.trace.pricing import cost_usd
from support_resolver.trace.tracer import Tracer


def test_cost_sonnet():
    # 1M input at $3 + 1M output at $15
    assert cost_usd("claude/sonnet", 1_000_000, 1_000_000) == pytest.approx(18.0)
    assert cost_usd("claude", 1000, 0) == pytest.approx(0.003)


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
    assert tot["cost_usd"] == pytest.approx(3000 * 3 / 1e6 + 150 * 15 / 1e6)


def test_model_call_event_gets_cost(tmp_path):
    t = Tracer("run-2", tmp_path, model="claude/haiku")
    t.event("model_call", step=1, latency_ms=1, prompt_tokens=1_000_000, completion_tokens=0)
    line = json.loads((tmp_path / "run-2.jsonl").read_text())
    assert line["cost_usd"] == pytest.approx(1.0)


def test_tracer_records_tool_names(tmp_path):
    t = Tracer("r3", tmp_path)
    t.event("tool_call", step=1, name="get_order", args={}, result={}, latency_ms=1)
    t.event("tool_call", step=2, name="send_reply", args={}, result={}, latency_ms=1)
    assert t.tool_names == ["get_order", "send_reply"]
