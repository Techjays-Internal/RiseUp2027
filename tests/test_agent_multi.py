"""Router + specialists agent tests with a scripted chat model: no network, deterministic.

One ScriptedChatModel serves the router and every specialist, so its responses are consumed in run order.
"""

import json
from dataclasses import replace

import pytest
from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from support_resolver.agent.agent_multi import SPECIALIST_TOOLS, parse_route, resume_multi, run_ticket_multi
from support_resolver.agent.prompt import SYSTEM_PROMPT
from support_resolver.config import Settings
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import REGISTRY, make_context
from support_resolver.trace.tracer import Tracer
from fakes_lc import ScriptedChatModel

MAYA = "maya.k@example.com"
OVERRIDES = {"orders": [
    {"id": "O-1042", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 24.99},
    {"id": "O-1060", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 89.0},
    {"id": "O-1061", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 75.0},
    {"id": "O-1080", "customer_email": MAYA, "status": "placed", "total": 30.0},
]}
TICKET = {"from": MAYA, "subject": "Problems", "body": "Order O-1042 came broken. Refund please."}
GET_1042 = ("get_order", {"order_id": "O-1042"})
GET_1080 = ("get_order", {"order_id": "O-1080"})
CHECK_1042 = ("check_refund_eligibility", {"order_id": "O-1042"})
REFUND_1042 = ("issue_refund", {"order_id": "O-1042", "reason": "broken"})
REFUND_1060 = ("issue_refund", {"order_id": "O-1060", "reason": "broken"})
REFUND_1061 = ("issue_refund", {"order_id": "O-1061", "reason": "broken"})
CANCEL_1080 = ("cancel_order", {"order_id": "O-1080", "reason": "changed my mind"})
DONE = ("send_reply", {"message": "All sorted.", "kind": "info"})


def route(*names, reason="test"):
    return [("route", {"specialists": list(names), "reason": reason})]


@pytest.fixture
def env(tmp_path):
    conn = connect(build_db(tmp_path / "t.db", OVERRIDES))
    settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", max_steps=10, runs_dir=tmp_path,
                        retry_backoff_s=(0.0,))
    yield conn, settings, tmp_path, InMemorySaver()
    conn.close()


def events(tracer):
    return [json.loads(line) for line in tracer.path.read_text().splitlines()]


def _run(env, responses, *, checkpointer=False, **settings_kw):
    conn, settings, tmp, saver = env
    tracer = Tracer("seg1", tmp, model=settings.model)
    model = ScriptedChatModel(responses)
    r = run_ticket_multi(TICKET, make_context(conn, MAYA, None), replace(settings, **settings_kw), tracer,
                         model=model, checkpointer=saver if checkpointer else None)
    return r, tracer, model


def _resume(env, first, decisions, responses):
    conn, settings, tmp, saver = env
    tracer = Tracer("seg2", tmp, model=settings.model)
    model = ScriptedChatModel(responses)
    r = resume_multi(first.thread_id, first.pending, decisions, make_context(conn, MAYA, None), settings, tracer,
                     model=model, checkpointer=saver, resumed_from=first.run_id, ticket={"from": MAYA},
                     previous=first)
    return r, tracer, model


def _count(conn, sql, *args):
    return conn.execute(sql, args).fetchone()[0]


def _call(name, args):
    return {"name": name, "args": args, "id": "c1"}


def test_specialist_tools_table():
    shared = {"get_order", "get_customer", "list_orders", "search_policy", "escalate_to_human", "send_reply"}
    assert set(SPECIALIST_TOOLS["orders"]) == shared
    assert set(SPECIALIST_TOOLS["cancellations"]) == shared | {"cancel_order"}
    assert set(SPECIALIST_TOOLS["refunds"]) == shared | {"check_refund_eligibility", "check_replacement_eligibility",
                                                         "issue_refund", "create_replacement"}
    assert set(SPECIALIST_TOOLS["fallback"]) == set(REGISTRY)


def test_parse_route():
    assert parse_route([_call("route", {"specialists": ["refunds"]})])[0] == ["refunds"]
    names, reason = parse_route([_call("route", {"specialists": ["refunds"], "reason": "broken mug"})])
    assert (names, reason) == (["refunds"], "broken mug")
    # Review Focus 5: deduplicated in order and capped at 3, no fallback
    many = ["refunds", "refunds", "orders", "cancellations", "orders"]
    assert parse_route([_call("route", {"specialists": many})])[0] == ["refunds", "orders", "cancellations"]
    # only the first route call counts
    two = [_call("route", {"specialists": ["orders"]}), _call("route", {"specialists": ["refunds"]})]
    assert parse_route(two)[0] == ["orders"]
    for bad in ([], [_call("get_order", {"order_id": "O-1"})], [_call("route", {"specialists": []})],
                [_call("route", {"specialists": ["billing"]})], [_call("route", {"specialists": "refunds"})],
                [_call("route", {})]):
        names, reason = parse_route(bad)
        assert names is None and reason
    assert "billing" in parse_route([_call("route", {"specialists": ["refunds", "billing"]})])[1]


def test_single_specialist_refund(env):
    conn = env[0]
    r, tracer, model = _run(env, [route("refunds", reason="broken item"), [GET_1042], [CHECK_1042], [REFUND_1042],
                                  [DONE]])
    assert (r.outcome, r.stop_reason, r.route, r.paused_agent) == ("refunded", "final", ["refunds"], None)
    assert r.steps == 5 and r.reply == "All sorted."
    assert conn.execute("SELECT amount FROM refunds").fetchone()[0] == 24.99
    ev = events(tracer)
    routes = [e for e in ev if e["type"] == "route"]
    assert len(routes) == 1 and routes[0]["specialists"] == ["refunds"] and routes[0]["reason"] == "broken item"
    assert [e["agent"] for e in ev if e["type"] == "model_call"] == ["router"] + ["refunds"] * 4
    assert not [e for e in ev if e["type"] == "router_fallback"]
    assert ev[0]["type"] == "run_start" and ev[-1]["type"] == "run_end"
    assert ev[-1]["steps"] == 5
    # the router binds only `route`; the specialist sees its own prompt
    assert model.bound[0] == ["route"]
    assert "refunds specialist" in model.inputs[1][0].content


def test_two_specialists_share_history_and_last_replies(env):
    conn = env[0]
    r, tracer, model = _run(env, [route("cancellations", "refunds"),
                                  [GET_1080], [CANCEL_1080], "Cancelled O-1080.",
                                  [GET_1042], [REFUND_1042], [DONE]])
    assert (r.stop_reason, r.route) == ("final", ["cancellations", "refunds"])
    assert [a["type"] for a in r.actions].count("reply") == 1
    assert _count(conn, "SELECT COUNT(*) FROM replies") == 1
    assert _count(conn, "SELECT status FROM orders WHERE id = 'O-1080'") == "cancelled"
    assert _count(conn, "SELECT COUNT(*) FROM refunds") == 1
    # the first specialist works without send_reply; the last one has it
    first_bound, last_bound = model.bound[1], model.bound[-1]
    assert "send_reply" not in first_bound and "cancel_order" in first_bound
    assert "send_reply" in last_bound and "issue_refund" in last_bound
    # the second specialist's first input holds the first's tool results, its own prompt only, and the handoff
    second = model.inputs[4]
    systems = [m for m in second if isinstance(m, SystemMessage)]
    assert len(systems) == 1 and "refunds specialist" in systems[0].content
    assert any(isinstance(m, ToolMessage) and m.name == "get_order" and "O-1080" in m.content for m in second)
    assert "refunds specialist" in second[-1].content and second[-1].type == "human"
    ev = events(tracer)
    assert [e["agent"] for e in ev if e["type"] == "model_call"] == (["router"] + ["cancellations"] * 3
                                                                     + ["refunds"] * 3)


def _assert_fallback(r, tracer, model):
    assert r.route == ["fallback"]
    ev = events(tracer)
    fb = [e for e in ev if e["type"] == "router_fallback"]
    assert len(fb) == 1 and fb[0]["reason"]
    assert not [e for e in ev if e["type"] == "route"]
    assert set(model.bound[-1]) == set(REGISTRY)
    assert model.inputs[-1][0].content == SYSTEM_PROMPT
    assert [e["agent"] for e in ev if e["type"] == "model_call"][-1] == "fallback"
    return fb[0]


def test_router_fallback_on_bad_route(env):
    r, tracer, model = _run(env, ["I think refunds.", [REFUND_1042], [DONE]])
    assert (r.outcome, r.stop_reason) == ("refunded", "final")
    fb = _assert_fallback(r, tracer, model)
    assert "route" in fb["reason"]
    assert r.steps == 3


def test_router_exception_falls_back(env):
    r, tracer, model = _run(env, [ValueError("boom"), [REFUND_1042], [DONE]])
    assert (r.outcome, r.stop_reason) == ("refunded", "final")
    fb = _assert_fallback(r, tracer, model)
    assert "ValueError" in fb["reason"] and "boom" in fb["reason"]
    assert not [e for e in events(tracer) if e["type"] == "model_retry"]  # not transient: no retry


def test_router_unknown_name_falls_back(env):
    r, tracer, model = _run(env, [route("billing"), [DONE]])
    fb = _assert_fallback(r, tracer, model)
    assert "billing" in fb["reason"]


def test_router_counts_as_a_step(env):
    r, tracer, model = _run(env, [route("refunds"), [GET_1042], [DONE]], max_steps=2)
    assert r.stop_reason == "max_steps" and r.steps == 2 and model.calls == 2
    assert [e["agent"] for e in events(tracer) if e["type"] == "model_call"] == ["router", "refunds"]


def test_pause_in_first_specialist_then_deny_runs_the_rest(env):
    conn = env[0]
    first, tracer1, _ = _run(env, [route("refunds", "orders"), [GET_1042], [REFUND_1060]], checkpointer=True)
    assert (first.stop_reason, first.outcome) == ("paused", "pending_approval")
    assert (first.paused_agent, first.route, first.thread_id) == ("refunds", ["refunds", "orders"], "seg1")
    assert len(first.pending) == 1 and first.pending[0].payload["order_id"] == "O-1060"
    assert _count(conn, "SELECT COUNT(*) FROM replies") == 1  # the holding reply
    assert events(tracer1)[-1]["stop_reason"] == "paused"

    r, tracer, model = _resume(env, first, {first.pending[0].approval_id: ("deny", "duplicate claim")},
                               ["Refund of O-1060 was declined by review.",
                                [("send_reply", {"message": "Sorry, declined.", "kind": "refusal"})]])
    assert (r.stop_reason, r.outcome) == ("final", "refused")
    assert (r.route, r.paused_agent, r.resumed_from, r.thread_id) == (["refunds", "orders"], None, "seg1", "seg1")
    assert _count(conn, "SELECT decision FROM approval_requests") == "denied"
    assert _count(conn, "SELECT COUNT(*) FROM refunds") == 0
    # the resumed refunds specialist saw the denial; orders saw the refunds history and the handoff
    assert "duplicate claim" in [m for m in model.inputs[0] if isinstance(m, ToolMessage)][-1].content
    orders_in = model.inputs[1]
    assert "orders specialist" in orders_in[0].content
    assert any(isinstance(m, ToolMessage) and "duplicate claim" in m.content for m in orders_in)
    ev = events(tracer)
    assert ev[0]["type"] == "run_start" and ev[0]["resumed_from"] == "seg1"
    assert [e["agent"] for e in ev if e["type"] == "model_call"] == ["refunds", "orders"]


def test_two_gated_calls_in_one_batch(env):
    conn = env[0]
    first, _, _ = _run(env, [route("refunds", "orders"), [REFUND_1060, REFUND_1061]], checkpointer=True)
    assert first.stop_reason == "paused" and first.paused_agent == "refunds" and len(first.pending) == 2
    assert {p.payload["order_id"] for p in first.pending} == {"O-1060", "O-1061"}
    by_order = {p.payload["order_id"]: p.approval_id for p in first.pending}
    decisions = {by_order["O-1060"]: ("approve", None), by_order["O-1061"]: ("deny", "no evidence")}
    with pytest.raises(ValueError):
        _resume(env, first, {by_order["O-1060"]: ("approve", None)}, [])
    r, _, _ = _resume(env, first, decisions, ["Refunded O-1060, O-1061 declined.", [DONE]])
    assert r.stop_reason == "final"
    assert [tuple(x) for x in conn.execute("SELECT order_id, amount FROM refunds")] == [("O-1060", 89.0)]
    rows = {x["order_id"]: x["decision"] for x in conn.execute("SELECT order_id, decision FROM approval_requests")}
    assert rows == {"O-1060": "approved", "O-1061": "denied"}


def test_resume_refuses_thread_not_waiting(env):
    first, _, _ = _run(env, [route("refunds"), [REFUND_1060]], checkpointer=True)
    _resume(env, first, {first.pending[0].approval_id: ("approve", None)}, [[DONE]])
    with pytest.raises(ValueError):
        _resume(env, first, {first.pending[0].approval_id: ("approve", None)}, [[DONE]])


def test_non_final_send_reply_is_refused(env):
    conn = env[0]
    r, tracer, model = _run(env, [route("orders", "refunds"),
                                  [("send_reply", {"message": "Early reply", "kind": "info"})], "Looked at it.",
                                  [DONE]])
    assert (r.stop_reason, r.route) == ("final", ["orders", "refunds"])
    assert [a["message"] for a in r.actions if a["type"] == "reply"] == ["All sorted."]
    assert [x["message"] for x in conn.execute("SELECT message FROM replies")] == ["All sorted."]
    err = [m for m in model.inputs[2] if isinstance(m, ToolMessage)]
    assert len(err) == 1 and err[0].status == "error" and "send_reply" in err[0].content


def test_cost_cap_in_second_specialist_stops_run(env):
    # each scripted call costs $0.0003: router, 2 cancellations calls, 1 refunds call, then the cap
    r, tracer, model = _run(env, [route("cancellations", "refunds", "orders"), [GET_1080], "Checked O-1080.",
                                  [GET_1042]], max_cost_usd=0.001)
    assert r.stop_reason == "cost_cap" and model.calls == 4
    ev = events(tracer)
    assert len([e for e in ev if e["type"] == "cost_cap"]) == 1
    assert "orders" not in [e.get("agent") for e in ev if e["type"] == "model_call"]
    assert ev[-1]["stop_reason"] == "cost_cap"


def test_no_reply_from_last_specialist(env):
    r, _, model = _run(env, [route("orders"), "Nothing to do.", "Still nothing."])
    assert r.stop_reason == "no_reply" and model.calls == 3  # router, specialist, one nudge


def test_router_transient_failure_still_counts_as_a_step(env):
    import httpx
    import openai

    timeout = openai.APITimeoutError(request=httpx.Request("POST", "http://x"))
    r, tracer, model = _run(env, [timeout, [GET_1042], [DONE]], model_retries=0)
    assert r.route == ["fallback"] and r.stop_reason == "final" and model.calls == 3
    assert r.steps == 3
    assert [e["step"] for e in events(tracer) if e["type"] == "model_call"] == [2, 3]
