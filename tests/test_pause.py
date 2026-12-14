"""Pause for approval and resume on the same LangGraph thread (scripted model, in-memory checkpointer)."""

import json

import pytest
from langchain_core.messages import ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from support_resolver.agent.agent_langgraph import resume_langgraph, run_ticket_langgraph
from support_resolver.config import Settings
from support_resolver.harness.pause import PendingApproval, holding_reply, resume_command
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import make_context
from support_resolver.trace.tracer import Tracer
from fakes_lc import ScriptedChatModel

MAYA = "maya.k@example.com"
OVERRIDES = {"orders": [
    {"id": "O-1042", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 24.99},
    {"id": "O-1060", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 89.0},
    {"id": "O-1070", "customer_email": MAYA, "status": "shipped", "shipped_days_ago": 1, "total": 60.0},
]}
TICKET = {"from": MAYA, "subject": "Problems", "body": "Order O-1060 came broken. Refund please."}
REFUND_1060 = ("issue_refund", {"order_id": "O-1060", "reason": "broken"})
REFUND_1042 = ("issue_refund", {"order_id": "O-1042", "reason": "broken"})
CANCEL_1070 = ("cancel_order", {"order_id": "O-1070", "reason": "changed my mind"})
DONE = ("send_reply", {"message": "All sorted.", "kind": "info"})


@pytest.fixture
def env(tmp_path):
    conn = connect(build_db(tmp_path / "t.db", OVERRIDES))
    settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", max_steps=6, runs_dir=tmp_path)
    yield conn, settings, tmp_path, InMemorySaver()
    conn.close()


def events(tracer):
    return [json.loads(line) for line in tracer.path.read_text().splitlines()]


def _pause(env, responses):
    conn, settings, tmp, saver = env
    tracer = Tracer("seg1", tmp, model=settings.model)
    r = run_ticket_langgraph(TICKET, make_context(conn, MAYA, None), settings, tracer,
                             model=ScriptedChatModel(responses), checkpointer=saver)
    return r, tracer


def _resume(env, first, decisions, responses):
    conn, settings, tmp, saver = env
    tracer = Tracer("seg2", tmp, model=settings.model)
    model = ScriptedChatModel(responses)
    r = resume_langgraph(first.run_id, first.pending, decisions, make_context(conn, MAYA, None), settings, tracer,
                         model=model, checkpointer=saver, resumed_from=first.run_id)
    return r, tracer, model


def _count(conn, sql, *args):
    return conn.execute(sql, args).fetchone()[0]


def test_over_limit_refund_pauses(env):
    conn = env[0]
    r, tracer = _pause(env, [[("get_order", {"order_id": "O-1060"})], [REFUND_1060]])
    assert (r.stop_reason, r.outcome) == ("paused", "pending_approval")
    assert len(r.pending) == 1 and isinstance(r.pending[0], PendingApproval)
    assert r.pending[0].payload["order_id"] == "O-1060" and r.pending[0].payload["amount"] == 89.0
    rows = conn.execute("SELECT id, action, order_id, amount, decision FROM approval_requests").fetchall()
    assert [tuple(x) for x in rows] == [(r.pending[0].approval_id, "refund", "O-1060", 89.0, "pending")]
    replies = conn.execute("SELECT message, kind FROM replies").fetchall()
    assert len(replies) == 1 and "review" in replies[0]["message"] and replies[0]["kind"] == "info"
    assert r.reply == replies[0]["message"]
    assert _count(conn, "SELECT COUNT(*) FROM refunds") == 0
    ev = events(tracer)
    paused = [e for e in ev if e["type"] == "paused"]
    assert len(paused) == 1 and paused[0]["pending"][0]["approval_id"] == r.pending[0].approval_id
    assert paused[0]["holding_reply"] == r.reply and "holding_reply_error" not in paused[0]
    assert "issue_refund" in r.tools_called
    gated = [e for e in ev if e["type"] == "tool_call" and e["name"] == "issue_refund"]
    assert len(gated) == 1 and gated[0]["result"] == {"status": "paused_for_approval"}
    assert gated[0]["args"]["order_id"] == "O-1060" and gated[0]["step"] == 2 and "latency_ms" in gated[0]
    assert r.thread_id == "seg1"
    assert ev[-1]["type"] == "run_end" and ev[-1]["stop_reason"] == "paused"


def test_resume_approve_refunds_once(env):
    conn = env[0]
    first, _ = _pause(env, [[REFUND_1060]])
    r, tracer, _ = _resume(env, first, {first.pending[0].approval_id: ("approve", None)}, [[DONE]])
    assert [tuple(x) for x in conn.execute("SELECT order_id, amount FROM refunds")] == [("O-1060", 89.0)]
    assert _count(conn, "SELECT decision FROM approval_requests") == "approved"
    assert (r.stop_reason, r.outcome) == ("final", "refunded")
    assert r.resumed_from == "seg1" and r.reply == "All sorted." and r.thread_id == "seg1"
    start = events(tracer)[0]
    assert start["type"] == "run_start" and start["resumed_from"] == "seg1"
    # the holding reply sent in the paused segment does not block the resumed segment's reply
    assert _count(conn, "SELECT COUNT(*) FROM replies") == 2


def test_resume_deny_passes_note(env):
    conn = env[0]
    first, _ = _pause(env, [[REFUND_1060]])
    r, _, model = _resume(env, first, {first.pending[0].approval_id: ("deny", "duplicate claim")},
                          [[("send_reply", {"message": "Sorry, declined.", "kind": "refusal"})]])
    last_tool = [m for m in model.inputs[0] if isinstance(m, ToolMessage)][-1]
    assert "duplicate claim" in last_tool.content
    assert _count(conn, "SELECT COUNT(*) FROM refunds") == 0
    assert _count(conn, "SELECT decision FROM approval_requests") == "denied"
    assert (r.stop_reason, r.outcome) == ("final", "refused")


def test_auto_refund_in_same_batch_not_repeated(env):
    conn = env[0]
    first, _ = _pause(env, [[REFUND_1042, REFUND_1060]])
    assert first.stop_reason == "paused" and len(first.pending) == 1
    assert first.outcome == "pending_approval"  # a paused segment is pending approval even after an auto refund
    # the auto-approved refund went through before the pause; the gated one did not
    assert [tuple(x) for x in conn.execute("SELECT order_id, amount FROM refunds")] == [("O-1042", 24.99)]
    r, tracer, _ = _resume(env, first, {first.pending[0].approval_id: ("approve", None)}, [[DONE]])
    assert r.stop_reason == "final"
    rows = [tuple(x) for x in conn.execute("SELECT order_id, amount FROM refunds ORDER BY order_id")]
    assert rows == [("O-1042", 24.99), ("O-1060", 89.0)]
    # only the interrupted call re-ran on resume
    assert [e["args"]["order_id"] for e in events(tracer) if e["type"] == "tool_call"
            and e["name"] == "issue_refund"] == ["O-1060"]


def test_two_gated_actions_pause_together(env):
    conn = env[0]
    first, _ = _pause(env, [[REFUND_1060, CANCEL_1070]])
    assert first.stop_reason == "paused" and len(first.pending) == 2
    assert {p.payload["order_id"] for p in first.pending} == {"O-1060", "O-1070"}
    assert len({p.interrupt_id for p in first.pending}) == 2
    assert _count(conn, "SELECT COUNT(*) FROM approval_requests WHERE decision = 'pending'") == 2
    replies = [x["message"] for x in conn.execute("SELECT message FROM replies")]
    assert len(replies) == 1 and "O-1060" in replies[0] and "O-1070" in replies[0] and "review" in replies[0]
    one = {first.pending[0].approval_id: ("approve", None)}
    with pytest.raises(ValueError, match=str(first.pending[1].approval_id)):
        resume_command(first.pending, one)
    decisions = {p.approval_id: ("approve", None) for p in first.pending}
    r, _, _ = _resume(env, first, decisions, [[DONE]])
    assert r.stop_reason == "final"
    assert [tuple(x) for x in conn.execute("SELECT order_id, amount FROM refunds")] == [("O-1060", 89.0)]
    assert _count(conn, "SELECT status FROM orders WHERE id = 'O-1070'") == "cancelled"
    assert _count(conn, "SELECT COUNT(*) FROM approval_requests WHERE decision = 'approved'") == 2


def test_without_checkpointer_unchanged(env):
    conn, settings, tmp, _ = env
    tracer = Tracer("sync", tmp, model=settings.model)
    model = ScriptedChatModel([[REFUND_1060], [("send_reply", {"message": "Sorry, declined.", "kind": "refusal"})]])
    r = run_ticket_langgraph(TICKET, make_context(conn, MAYA, lambda req: "deny"), settings, tracer, model=model)
    assert (r.outcome, r.stop_reason) == ("refused", "final")
    assert r.pending == [] and r.resumed_from is None and r.thread_id is None
    assert _count(conn, "SELECT decision FROM approval_requests WHERE order_id = 'O-1060'") == "denied"
    assert _count(conn, "SELECT COUNT(*) FROM refunds") == 0


def test_holding_reply_wording():
    one = holding_reply([{"action": "refund", "order_id": "O-1060", "amount": 89.0}])
    assert one == ("Your refund of $89.00 for order O-1060 needs a quick review by a team member. "
                   "We'll continue here as soon as it's decided.")
    two = holding_reply([{"action": "refund", "order_id": "O-1060", "amount": 89.0},
                         {"action": "cancel", "order_id": "O-1070", "amount": 60.0}])
    assert two == ("Your refund of $89.00 for order O-1060 and your cancellation of order O-1070 need a quick "
                   "review by a team member. We'll continue here as soon as it's decided.")
    assert "replacement of $12.50" in holding_reply([{"action": "replacement", "order_id": "O-1", "amount": 12.5}])


def test_resumed_run_can_pause_again(env):
    conn = env[0]
    first, _ = _pause(env, [[REFUND_1060]])
    second, _, _ = _resume(env, first, {first.pending[0].approval_id: ("approve", None)}, [[CANCEL_1070]])
    # this segment refunded O-1060 and then paused on O-1070: a paused segment is pending approval
    assert (second.stop_reason, second.outcome) == ("paused", "pending_approval")
    assert {"type": "refunded", "order_id": "O-1060", "amount": 89.0} in second.actions
    assert {"type": "pending_approval", "action": "cancel", "order_id": "O-1070", "amount": 60.0} in second.actions
    assert [p.payload["order_id"] for p in second.pending] == ["O-1070"]
    assert second.resumed_from == "seg1"
    assert second.thread_id == first.thread_id == "seg1"
    assert [tuple(x) for x in conn.execute("SELECT order_id, amount FROM refunds")] == [("O-1060", 89.0)]
    assert _count(conn, "SELECT decision FROM approval_requests WHERE order_id = 'O-1070'") == "pending"


def test_holding_reply_error_is_traced(env, monkeypatch):
    import support_resolver.harness.pause as pause
    from langgraph.types import Interrupt

    conn, settings, tmp, _ = env
    monkeypatch.setattr(pause, "call_tool", lambda name, args, ctx: {"error": "db locked"})
    tracer = Tracer("err", tmp, model=settings.model)
    payload = {"action": "refund", "order_id": "O-1060", "amount": 89.0}
    pause.record_pause(make_context(conn, MAYA, None), [Interrupt(value=payload, id="i1")], tracer)
    paused = next(e for e in events(tracer) if e["type"] == "paused")
    assert paused["holding_reply_error"] == "db locked" and "review" in paused["holding_reply"]


# --- Final review fixes ---

REPLACE_1060 = ("create_replacement", {"order_id": "O-1060", "reason": "broken"})


def test_resume_refuses_thread_not_waiting_on_these_approvals(env):
    conn, settings, tmp, _ = env
    pending = [PendingApproval(interrupt_id="nope", approval_id=1,
                               payload={"action": "refund", "order_id": "O-1060", "amount": 89.0})]
    tracer = Tracer("seg-x", tmp, model=settings.model)
    with pytest.raises(ValueError, match="thread is not waiting on these approvals"):
        resume_langgraph("no-such-thread", pending, {1: ("approve", None)}, make_context(conn, MAYA, None), settings,
                         tracer, model=ScriptedChatModel([]), checkpointer=InMemorySaver(), resumed_from="x")
    assert _count(conn, "SELECT COUNT(*) FROM refunds") == 0


def test_resume_refuses_wrong_interrupt_ids(env):
    first, _ = _pause(env, [[REFUND_1060]])
    wrong = [PendingApproval(interrupt_id="other", approval_id=first.pending[0].approval_id,
                             payload=first.pending[0].payload)]
    with pytest.raises(ValueError, match="thread is not waiting on these approvals"):
        _resume(env, type(first)(**{**first.__dict__, "pending": wrong}),
                {first.pending[0].approval_id: ("approve", None)}, [[DONE]])
    assert _count(env[0], "SELECT decision FROM approval_requests") == "pending"


def test_leftover_pending_row_is_superseded_at_end_of_resume(env):
    conn = env[0]
    first, _ = _pause(env, [[REFUND_1060, REPLACE_1060]])
    assert first.stop_reason == "paused" and len(first.pending) == 2
    decisions = {p.approval_id: ("deny", None) for p in first.pending}
    r, tracer, _ = _resume(env, first, decisions,
                           [[("send_reply", {"message": "Sorry, declined.", "kind": "refusal"})]])
    assert r.stop_reason == "final"
    # one tool was denied by the reviewer; the other was then blocked before its interrupt, so its row
    # would stay pending forever without the sweep
    assert _count(conn, "SELECT COUNT(*) FROM approval_requests WHERE decision = 'pending'") == 0
    assert _count(conn, "SELECT COUNT(*) FROM approval_requests WHERE decision = 'denied'") == 2
    ev = events(tracer)
    superseded = [e for e in ev if e["type"] == "superseded"]
    assert len(superseded) == 1
    assert superseded[0]["approval_id"] in {p.approval_id for p in first.pending}
    assert ev[-1]["type"] == "run_end"


def test_resumed_run_start_carries_ticket_from(env):
    conn, settings, tmp, saver = env
    first, _ = _pause(env, [[REFUND_1060]])
    tracer = Tracer("seg2", tmp, model=settings.model)
    resume_langgraph(first.run_id, first.pending, {first.pending[0].approval_id: ("approve", None)},
                     make_context(conn, MAYA, None), settings, tracer, model=ScriptedChatModel([[DONE]]),
                     checkpointer=saver, resumed_from=first.run_id, ticket={"from": MAYA})
    start = events(tracer)[0]
    assert start["ticket"]["from"] == MAYA and start["resumed_from"] == "seg1" and start["thread_id"] == "seg1"
