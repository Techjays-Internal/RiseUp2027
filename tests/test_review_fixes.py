"""Fixes from the review of case mode: money can't go out twice, a handoff is always recorded, statuses are
reported as they are, an offer that can't run is refused before the customer confirms, and the agent
copes with empty replies, budget stops after an action and failed turns. Real case modules, no fakes."""

from dataclasses import replace

import pytest

from support_agent.agents.langgraph_agent import BUDGET_REPLY_AFTER_ACTION, EMPTY_REPLY, SupportAgent
from support_agent.case import builder
from support_agent.skills.billing.tools import BillingArgs, resolve_billing
from support_agent.skills.cancel_modify.tools import CancelArgs, cancel_order
from support_agent.store.approvals import decide
from support_agent.store.database import connect
from support_agent.store.seed import seed
from support_agent.tools import CASE_NAMES, Session, call_tool
from support_agent.tools.handlers import escalate
from support_agent.tools.schemas import EscalateArgs, OrderArgs

from .conftest import EMILY, TODAY, ai, tool_call


def _owner(db, order_id: str) -> str:
    with connect(db) as conn:
        return conn.execute("SELECT customer_id FROM orders WHERE id = ?", (order_id,)).fetchone()["customer_id"]


def _as_owner(settings, tracer, order_id: str, **kw) -> Session:
    return Session(db_path=settings.db_path, today=TODAY, tracer=tracer,
                   verified_customer_id=_owner(settings.db_path, order_id), **kw)


def _rows(db, order_id: str) -> list[dict]:
    with connect(db) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT action, status, amount, resolves FROM actions WHERE order_id = ? ORDER BY id", (order_id,))]


def _charge_twice(db, order_id: str) -> int:
    """Add a second captured payment equal to the order amount. Returns the total captured."""
    with connect(db) as conn:
        amount = conn.execute("SELECT amount FROM orders WHERE id = ?", (order_id,)).fetchone()["amount"]
        conn.execute("INSERT INTO payments (order_id, amount, status, method, reference, created_on) "
                     "VALUES (?, ?, 'captured', 'card', 'PAY-TEST-2', ?)", (order_id, amount, str(TODAY)))
    return amount * 2


# ---- money never goes out twice -------------------------------------------------------------------
@pytest.mark.parametrize("first", ["duplicate", "cancel"])
def test_cancel_and_duplicate_refund_never_exceed_what_was_charged(settings, tracer, first):
    captured = _charge_twice(settings.db_path, "A1010")  # unshipped, prepaid
    s = _as_owner(settings, tracer, "A1010")
    steps = [lambda: resolve_billing(s, BillingArgs(order_id="A1010", issue="duplicate_charge")),
             lambda: cancel_order(s, CancelArgs(order_id="A1010"))]
    for step in (steps if first == "duplicate" else steps[::-1]):
        step()
    out = sum(r["amount"] for r in _rows(settings.db_path, "A1010"))
    assert out == captured  # everything charged comes back exactly once


def test_duplicate_refund_refused_after_a_cancellation_returned_everything(settings, tracer):
    _charge_twice(settings.db_path, "A1010")
    s = _as_owner(settings, tracer, "A1010")
    assert cancel_order(s, CancelArgs(order_id="A1010"))["ok"]
    r = resolve_billing(s, BillingArgs(order_id="A1010", issue="duplicate_charge"))
    assert not r["ok"] and "already been refunded" in r["error"]


# ---- P4: a handoff is always recorded -------------------------------------------------------------
def test_escalate_on_a_resolved_order_records_a_follow_up(settings, tracer):
    s = _as_owner(settings, tracer, "A1018")  # seeded: refund awaiting approval
    before = _rows(settings.db_path, "A1018")
    r = escalate(s, EscalateArgs(topic="refund decision", summary="Customer disagrees and wants a person.",
                                 order_id="A1018"))
    after = _rows(settings.db_path, "A1018")
    assert r["ok"] and r["action"] == "escalate"
    assert len(after) == len(before) + 1 and after[-1]["action"] == "escalate" and after[-1]["resolves"] == 0
    assert after[:len(before)] == before  # the original resolution is untouched


# ---- statuses are reported as they are ------------------------------------------------------------
def test_pending_or_rejected_duplicate_refund_is_not_called_refunded(settings, tracer):
    s = _as_owner(settings, tracer, "A1019")  # charged twice for an amount over the approval limit
    first = resolve_billing(s, BillingArgs(order_id="A1019", issue="duplicate_charge"))
    assert first["action"] == "refund_duplicate_pending_approval"
    again = resolve_billing(s, BillingArgs(order_id="A1019", issue="duplicate_charge"))
    assert not again["ok"] and "NOT been refunded" in again["error"]
    case = builder.open_case(s, OrderArgs(order_id="A1019"))
    line = next(x for x in case["not_available"] if "duplicate" in x)
    assert "NOT been refunded" in line and "already refunded" not in line

    with connect(settings.db_path) as conn:
        action_id = conn.execute("SELECT id FROM actions WHERE order_id = 'A1019' AND action = 'refund_duplicate'"
                                 ).fetchone()["id"]
    decide(settings.db_path, action_id, "reject", "reviewer")
    rejected = resolve_billing(s, BillingArgs(order_id="A1019", issue="duplicate_charge"))
    assert not rejected["ok"] and "rejected" in rejected["error"]


# ---- act through the real gate and the real case modules ------------------------------------------
def _case_session(settings, tracer, order_id: str) -> Session:
    return _as_owner(settings, tracer, order_id, mode="case", confirm_writes=True, turn=1)


def test_act_prepares_then_runs_with_real_case_modules(settings, tracer):
    s = _case_session(settings, tracer, "A1001")  # defective, replacement in stock
    args = {"order_id": "A1001", "action_id": "returns.exchange.defective"}
    first = call_tool(s, "act", args, allowed=CASE_NAMES)
    assert first.get("needs_confirmation") and _rows(settings.db_path, "A1001") == []
    s.turn = 2
    done = call_tool(s, "act", {**args, "note": "customer agreed"}, allowed=CASE_NAMES)
    assert done["ok"] and done["action"] == "exchange"
    assert [r["action"] for r in _rows(settings.db_path, "A1001")] == ["exchange"]


def test_act_refuses_an_address_without_a_pin_before_asking_the_customer(settings, tracer):
    s = _case_session(settings, tracer, "A1010")
    r = call_tool(s, "act", {"order_id": "A1010", "action_id": "cancel_modify.change_address",
                             "new_address": "18 Banyan Lane, Kochi"}, allowed=CASE_NAMES)
    assert not r["ok"] and not r.get("needs_confirmation") and "PIN" in r["error"]
    assert s.proposals == {}  # nothing was prepared, so there is nothing to confirm
    ok = call_tool(s, "act", {"order_id": "A1010", "action_id": "cancel_modify.change_address",
                              "new_address": "18 Banyan Lane, Kochi 682016"}, allowed=CASE_NAMES)
    assert ok.get("needs_confirmation")


# ---- the agent loop -------------------------------------------------------------------------------
def test_empty_model_reply_is_retried_once(settings, tracer, fake_llm):
    fake_llm([ai(""), ai("Hello, how can I help with your order?")])
    agent = SupportAgent(settings, tracer)
    assert agent.reply("hi") == "Hello, how can I help with your order?"
    assert [e["event"] for e in tracer.events].count("empty_reply") == 1


def test_two_empty_replies_give_a_plain_message_not_a_blank(settings, tracer, fake_llm):
    fake_llm([ai("")])
    assert SupportAgent(settings, tracer).reply("hi") == EMPTY_REPLY


ACT = {"order_id": "A1001", "action_id": "returns.exchange.defective"}


def _run_actions(settings, tracer) -> list[str]:
    with connect(settings.db_path) as conn:
        return [r["action"] for r in conn.execute("SELECT action FROM actions WHERE run_id = ? ORDER BY id",
                                                  (tracer.run_id,))]


def test_budget_stop_after_a_completed_action_records_no_handoff(settings, tracer, fake_llm):
    fake_llm([ai(calls=[tool_call("verify_customer", EMILY)]), ai(calls=[tool_call("act", ACT)]),
              ai("Shall I send the replacement?"),
              ai(calls=[tool_call("act", ACT, 2)]),                              # turn 2: carried out
              ai(calls=[tool_call("open_case", {"order_id": "A1001"}, 3)])])     # then the model loops
    agent = SupportAgent(replace(settings, agent_mode="case"), tracer)
    agent.reply("My headphones from A1001 are broken.")
    assert agent.reply("Yes please.") == BUDGET_REPLY_AFTER_ACTION
    assert _run_actions(settings, tracer) == ["exchange"]  # no spurious escalation


def test_a_failed_turn_does_not_expire_the_prepared_action(settings, tracer, fake_llm):
    fake = fake_llm([ai(calls=[tool_call("verify_customer", EMILY)]), ai(calls=[tool_call("act", ACT)]),
                     ai("Shall I send the replacement?"),
                     ai(calls=[tool_call("act", ACT, 2)]), ai("Done, it ships in 2 days.")])
    agent = SupportAgent(replace(settings, agent_mode="case"), tracer)
    agent.reply("My headphones from A1001 are broken.")
    fake.error = RuntimeError("gateway down")
    assert agent.reply("Yes please.").startswith("[assistant unavailable]")
    fake.error = None
    assert agent.reply("Yes please.") == "Done, it ships in 2 days."
    assert _run_actions(settings, tracer) == ["exchange"]


def test_seed_is_unchanged_by_these_tests(tmp_path):
    db = tmp_path / "fresh.db"
    seed(db, TODAY, filler=False)
    assert _rows(db, "A1010") == []
