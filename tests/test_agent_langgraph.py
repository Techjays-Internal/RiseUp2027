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
    r, _ = _run(env, [[("send_reply", {"message": "First.", "kind": "info"}),
                       ("send_reply", {"message": "Second.", "kind": "info"})]])
    assert [tuple(row) for row in conn.execute("SELECT message FROM replies")] == [("First.",)]
    assert (r.outcome, r.stop_reason, r.reply) == ("replied_only", "final", "First.")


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
    assert r.stop_reason == "model_error"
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


def _conn_err():
    import httpx
    import openai
    return openai.APIConnectionError(request=httpx.Request("POST", "http://x"))


def test_lg_retry_then_success_counts_one_step(env, monkeypatch):
    monkeypatch.setattr("support_resolver.harness.retry.time.sleep", lambda s: None)
    _, _, tracer = env
    r, model = _run(env, [_conn_err(), [REPLY]])
    assert r.stop_reason == "final" and r.steps == 1 and model.calls == 2
    evs = events(tracer)
    assert [e["type"] for e in evs].count("model_retry") == 1
    calls = [e for e in evs if e["type"] == "model_call"]
    assert len(calls) == 1 and calls[0]["step"] == 1
    assert evs[-1]["steps"] == 1


def test_lg_retry_does_not_eat_max_steps(env, monkeypatch):
    monkeypatch.setattr("support_resolver.harness.retry.time.sleep", lambda s: None)
    r, _ = _run(env, [_conn_err(), _conn_err(), [("get_order", {"order_id": "O-1042"})], [REPLY]], max_steps=2)
    assert r.stop_reason == "final" and r.steps == 2


def test_lg_gives_up_with_model_error(env, monkeypatch):
    monkeypatch.setattr("support_resolver.harness.retry.time.sleep", lambda s: None)
    _, _, tracer = env
    r, _ = _run(env, [_conn_err()] * 3)
    assert r.stop_reason == "model_error"
    assert [e["type"] for e in events(tracer)].count("model_retry") == 2


def test_lg_cost_cap_stops_before_second_call(env):
    _, _, tracer = env
    r, model = _run(env, [[("get_order", {"order_id": "O-1042"})]] * 20, max_cost_usd=0.0001)
    assert r.stop_reason == "cost_cap" and r.reply is None
    assert model.calls == 1
    evs = events(tracer)
    cap = next(e for e in evs if e["type"] == "cost_cap")
    assert cap["cap_usd"] == 0.0001 and cap["spent_usd"] > 0.0001
    assert evs[-1]["stop_reason"] == "cost_cap"


def test_lg_repeated_identical_call_stops_with_loop(env):
    _, _, tracer = env
    r, model = _run(env, [[("get_order", {"order_id": "O-1042"})]] * 10)
    assert (r.outcome, r.stop_reason) == ("no_reply", "loop")
    assert model.calls == 4 and r.steps == 4
    assert events(tracer)[-1]["stop_reason"] == "loop"


def test_lg_cap_already_set_skips_the_nudge(env):
    # The model ends with plain text while the cost cap is exhausted: no nudge reaches the model.
    r, model = _run(env, ["hello", [REPLY]], max_cost_usd=0.0001)
    assert r.stop_reason == "cost_cap" and r.reply is None
    assert model.calls == 1
    assert all(m.content != NUDGE for inputs in model.inputs for m in inputs)


def test_lg_loop_already_detected_skips_the_nudge(env):
    conn, settings, tracer = env
    model = ScriptedChatModel(["hello", [REPLY]])
    ctx = make_context(conn, MAYA, None)
    ctx.loop_detected = True
    r = run_ticket_langgraph(TICKET, ctx, settings, tracer, model=model)
    assert r.stop_reason == "loop" and r.reply is None
    assert model.calls == 0


REFUSE = ("send_reply", {"message": "Our order system is down.", "kind": "refusal"})


def test_lg_blind_refusal_is_bounced_once(env):
    conn, _, _ = env
    r, model = _run(env, [[REFUSE], [("get_order", {"order_id": "O-1042"})],
                          [("send_reply", {"message": "Order O-1042 can't be cancelled.", "kind": "refusal"})]])
    assert [tuple(row) for row in conn.execute("SELECT message FROM replies")] == [("Order O-1042 can't be cancelled.",)]
    assert (r.outcome, r.stop_reason, r.steps) == ("refused", "final", 3)


def test_lg_second_blind_refusal_goes_through(env):
    conn, _, _ = env
    r, _ = _run(env, [[REFUSE], [REFUSE]])
    assert (r.outcome, r.stop_reason, r.steps) == ("refused", "final", 2)
    assert conn.execute("SELECT COUNT(*) FROM replies").fetchone()[0] == 1


def test_langgraph_offers_only_enabled_tools():
    from support_resolver.agent.agent_langgraph import lc_tools

    assert "check_refund_eligibility" in {t.name for t in lc_tools()}
    assert "check_refund_eligibility" not in {t.name for t in lc_tools(disabled=("check_refund_eligibility",))}


def test_model_call_event_carries_agent_label(env):
    from support_resolver.agent.agent_langgraph import (TraceCallbacks, _guard, build_agent, finish_segment,
                                                          invoke_until_stop, lc_tools)
    from langchain_core.messages import HumanMessage

    conn, settings, tracer = env

    def run(label, tr):
        ctx = make_context(conn, MAYA, None)
        callbacks = TraceCallbacks(tr)
        callbacks.agent = label
        guard, guard_state = _guard(callbacks, tr, settings)
        agent = build_agent(ScriptedChatModel([[REPLY]]), lc_tools(), "You are a test agent.", None, callbacks, guard,
                            settings)
        config = {"recursion_limit": 20, "callbacks": [callbacks]}
        stop, error, interrupts = invoke_until_stop(agent, {"messages": [HumanMessage("hi")]}, ctx, settings,
                                                    callbacks, guard_state, config, None)
        assert (stop, error, interrupts) == ("final", None, [])
        r = finish_segment(ctx, tr, callbacks, stop, error, interrupts, config)
        assert (r.outcome, r.stop_reason, r.route, r.paused_agent) == ("replied_only", "final", None, None)
        return [e for e in events(tr) if e["type"] == "model_call"]

    labelled = run("refunds", tracer)
    assert len(labelled) == 1 and labelled[0]["agent"] == "refunds"
    assert labelled[0]["tool_calls"][0]["name"] == "send_reply"
    unlabelled = run(None, Tracer("lg2", settings.runs_dir, model=settings.model))
    assert len(unlabelled) == 1 and "agent" not in unlabelled[0]


def test_invoke_until_stop_expect_reply_false_does_not_nudge(env):
    from support_resolver.agent.agent_langgraph import (TraceCallbacks, _guard, build_agent, invoke_until_stop,
                                                          lc_tools)
    from langchain_core.messages import HumanMessage

    conn, settings, tracer = env

    def run(script, expect_reply):
        model = ScriptedChatModel(script)
        callbacks = TraceCallbacks(tracer)
        guard, guard_state = _guard(callbacks, tracer, settings)
        agent = build_agent(model, lc_tools(), "You are a test agent.", None, callbacks, guard, settings)
        result = invoke_until_stop(agent, {"messages": [HumanMessage("hi")]}, make_context(conn, MAYA, None),
                                   settings, callbacks, guard_state, {"recursion_limit": 20, "callbacks": [callbacks]},
                                   None, expect_reply=expect_reply)
        return result, model, callbacks

    lookup = [("get_order", {"order_id": "O-1042"})]
    (stop, error, interrupts), model, _ = run([lookup, []], expect_reply=False)
    assert (stop, error, interrupts) == (None, None, [])
    assert model.calls == 2  # the lookup and the text answer; no nudge

    (stop, error, interrupts), model, callbacks = run([lookup, [], []], expect_reply=True)
    assert (stop, error, interrupts) == ("no_reply", None, [])
    assert model.calls == 3 and callbacks.step == 3  # exactly one nudged call after the text answer
