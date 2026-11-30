"""LangGraph agent tests with a scripted chat model: no network, deterministic."""

import json
from dataclasses import replace

import pytest

from support_resolver.agent.agent_langgraph import _default_model, run_ticket_langgraph
from support_resolver.agent.loop_raw import NUDGE
from support_resolver.config import Settings
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import make_context
from support_resolver.trace.tracer import Tracer
from fakes_lc import ScriptedChatModel

MAYA = "maya.k@example.com"
OVERRIDES = {"orders": [
    {"id": "O-1042", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 24.99},
    {"id": "O-1060", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 89.0},
]}
TICKET = {"from": MAYA, "subject": "Mug arrived broken", "body": "Order O-1042 came in pieces. Refund please."}
REPLY = ("send_reply", {"message": "Refunded $24.99", "kind": "info"})


@pytest.fixture
def env(tmp_path):
    conn = connect(build_db(tmp_path / "t.db", OVERRIDES))
    settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", max_steps=6, runs_dir=tmp_path)
    tracer = Tracer("lg", tmp_path, model=settings.model)
    yield conn, settings, tracer
    conn.close()


def events(tracer):
    return [json.loads(line) for line in tracer.path.read_text().splitlines()]


def _run(env, responses, approver=None, **settings_kw):
    conn, settings, tracer = env
    model = ScriptedChatModel(responses)
    r = run_ticket_langgraph(TICKET, make_context(conn, MAYA, approver), replace(settings, **settings_kw), tracer,
                             model=model)
    return r, model


def test_lg_refund_in_window(env):
    conn, _, tracer = env
    r, _ = _run(env, [[("get_order", {"order_id": "O-1042"})],
                      [("issue_refund", {"order_id": "O-1042", "reason": "broken"})],
                      [REPLY]])
    assert (r.outcome, r.stop_reason) == ("refunded", "final")
    assert r.tools_called == ["get_order", "issue_refund", "send_reply"]
    assert r.reply == "Refunded $24.99" and r.steps == 3
    assert conn.execute("SELECT amount FROM refunds").fetchone()[0] == 24.99
    ev = events(tracer)
    types = [e["type"] for e in ev]
    assert types.count("model_call") == 3 and types.count("tool_call") == 3
    assert types[0] == "run_start" and types[-1] == "run_end"
    mc = next(e for e in ev if e["type"] == "model_call")
    assert (mc["step"], mc["prompt_tokens"], mc["completion_tokens"]) == (1, 100, 10)
    assert mc["tool_calls"][0]["name"] == "get_order"
    tc = next(e for e in ev if e["type"] == "tool_call")
    assert tc["name"] == "get_order" and tc["args"] == {"order_id": "O-1042"}
    assert tc["result"]["order_id"] == "O-1042" and tc["step"] == 1
    assert ev[-1]["outcome"] == "refunded" and ev[-1]["stop_reason"] == "final"
    assert ev[-1]["totals"]["model_calls"] == 3


def _one_model_call(tracer, r):
    # the guard ends the run without a model call, so it must not add model_call events
    assert [e["type"] for e in events(tracer)].count("model_call") == 1
    assert r.totals["model_calls"] == 1


def test_lg_stops_at_send_reply(env):
    _, _, tracer = env
    r, model = _run(env, [[REPLY], [("get_order", {"order_id": "O-1042"})]])
    assert r.stop_reason == "final"
    assert model.calls == 1
    _one_model_call(tracer, r)


def test_lg_reply_next_to_lookup_ends_run(env):
    # return_direct alone would go back to the model when the batch also holds a lookup
    _, _, tracer = env
    r, model = _run(env, [[("get_order", {"order_id": "O-1042"}), REPLY], [REPLY]])
    assert r.stop_reason == "final"
    assert model.calls == 1
    _one_model_call(tracer, r)


def test_lg_two_replies_in_one_batch_send_one(env):
    conn, _, _ = env
    r, _ = _run(env, [[("send_reply", {"message": "Sorry, no.", "kind": "refusal"}),
                       ("send_reply", {"message": "Second.", "kind": "info"})]])
    assert [tuple(row) for row in conn.execute("SELECT message FROM replies")] == [("Sorry, no.",)]
    assert (r.outcome, r.stop_reason, r.reply) == ("refused", "final", "Sorry, no.")


def test_default_model_never_uses_responses_api():
    # langchain-openai picks the Responses API by itself for "codex" models; SubAPI only has chat completions
    settings = Settings(base_url="http://127.0.0.1:1/v1", api_key="k", model="codex/gpt-5-codex")
    model = _default_model(settings)
    assert model.use_responses_api is False
    assert model._use_responses_api({"model": settings.model}) is False


@pytest.mark.parametrize("order", [["send_reply", "issue_refund"], ["issue_refund", "send_reply"]])
def test_lg_action_with_reply_rejected(env, order):
    conn, _, tracer = env
    calls = {"send_reply": REPLY, "issue_refund": ("issue_refund", {"order_id": "O-1042", "reason": "broken"})}
    r, _ = _run(env, [[calls[n] for n in order]])
    assert conn.execute("SELECT COUNT(*) FROM refunds").fetchone()[0] == 0
    assert r.outcome == "replied_only" and r.stop_reason == "final"
    refund = next(e for e in events(tracer) if e["type"] == "tool_call" and e["name"] == "issue_refund")
    assert "act first, then reply" in refund["result"]["error"]


def test_lg_parallel_lookups(env):
    _, _, tracer = env
    r, _ = _run(env, [[("get_order", {"order_id": "O-1042"}), ("check_refund_eligibility", {"order_id": "O-1042"})],
                      [REPLY]])
    assert r.stop_reason == "final"
    tool_events = {e["name"]: e for e in events(tracer) if e["type"] == "tool_call"}
    assert tool_events["get_order"]["result"]["order_id"] == "O-1042"
    assert tool_events["check_refund_eligibility"]["result"]["eligible"] is True
    assert sorted(r.tools_called) == ["check_refund_eligibility", "get_order", "send_reply"]


def test_lg_nudge_then_reply(env):
    r, model = _run(env, ["hello", [REPLY]])
    assert (r.outcome, r.stop_reason) == ("replied_only", "final")
    assert model.inputs[1][-1].content == NUDGE


def test_lg_no_reply_after_nudge(env):
    _, _, tracer = env
    r, model = _run(env, ["hello", "still nothing"])
    assert (r.outcome, r.stop_reason) == ("no_reply", "no_reply")
    assert model.calls == 2 and r.steps == 2
    assert events(tracer)[-1]["stop_reason"] == "no_reply"


def test_lg_max_steps(env):
    _, _, tracer = env
    r, model = _run(env, [[("get_order", {"order_id": "O-1042"})]] * 20, max_steps=3)
    assert (r.outcome, r.stop_reason) == ("no_reply", "max_steps")
    assert model.calls == 3 and r.steps == 3  # exactly max_steps model calls, as in loop_raw
    end = events(tracer)[-1]
    assert end["type"] == "run_end" and end["stop_reason"] == "max_steps"


def test_lg_nudge_then_steps_run_out(env):
    r, model = _run(env, ["hello"] + [[("get_order", {"order_id": "O-1042"})]] * 20, max_steps=3)
    assert (r.outcome, r.stop_reason) == ("no_reply", "max_steps")
    assert model.calls == 3


def test_lg_model_error(env):
    _, _, tracer = env
    r, _ = _run(env, [RuntimeError("boom")])
    assert r.stop_reason == "error"
    end = events(tracer)[-1]
    assert end["type"] == "run_end" and "boom" in end["error"]


def test_lg_invalid_arguments(env):
    _, _, tracer = env
    r, _ = _run(env, [[("get_order", {"order_id": 42})], [REPLY]])
    assert r.stop_reason == "final"
    first = next(e for e in events(tracer) if e["type"] == "tool_call")
    assert first["name"] == "get_order" and "error" in first["result"]


def test_lg_approval_denied_in_run(env):
    conn, _, _ = env
    r, _ = _run(env, [[("issue_refund", {"order_id": "O-1060", "reason": "broken"})],
                      [("send_reply", {"message": "Sorry, the refund was declined.", "kind": "refusal"})]],
                approver=lambda req: "deny")
    assert (r.outcome, r.stop_reason) == ("refused", "final")
    assert conn.execute("SELECT decision FROM approval_requests WHERE order_id = 'O-1060'").fetchone()[0] == "denied"
    assert conn.execute("SELECT COUNT(*) FROM refunds").fetchone()[0] == 0


def test_tracing_to_third_parties_is_off(monkeypatch):
    import importlib

    import support_resolver.agent.agent_langgraph as mod

    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    importlib.reload(mod)
    import os

    assert os.environ["LANGSMITH_TRACING"] == "false"
    assert os.environ["LANGCHAIN_TRACING_V2"] == "false"
