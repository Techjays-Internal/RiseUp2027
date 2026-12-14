"""Cancel / modify skill: C1-C3 in code, money through P2, address change doesn't close the order."""

from support_agent.skills.cancel_modify import policy
from support_agent.store.database import connect
from support_agent.tools import call_tool

JAMES = {"email": "james.walker@example.com", "phone_last4": "3344"}
LAURA = {"email": "laura.bennett@example.com", "phone_last4": "6621"}
DANIEL = {"email": "daniel.hughes@example.com", "phone_last4": "9038"}
NEW_ADDR = "27 Rose Garden Road, Kochi 682024"


def order(session, oid):
    with connect(session.db_path) as conn:
        return dict(conn.execute("SELECT status, ship_address FROM orders WHERE id = ?", (oid,)).fetchone())


def test_policy_rules():
    assert policy.can_cancel("placed").allowed and policy.can_cancel("packed").allowed
    assert not policy.can_cancel("shipped").allowed and not policy.can_cancel("cancelled").allowed
    assert policy.refund_on_cancel("cod", 0)[0] == 0 and policy.refund_on_cancel("prepaid", 1199)[0] == 1199
    assert not policy.can_change_address("placed", "27 Rose Garden Road, Kochi").allowed  # no PIN code
    assert policy.can_change_address("packed", NEW_ADDR).allowed
    assert not policy.can_change_address("shipped", NEW_ADDR).allowed


def test_cancel_prepaid_refunds_and_marks_cancelled(session):
    call_tool(session, "verify_customer", JAMES)
    r = call_tool(session, "cancel_order", {"order_id": "A1010"})
    assert r["ok"] and r["action"] == "cancel" and r["refund_inr"] == 1199
    assert order(session, "A1010")["status"] == "cancelled"
    again = call_tool(session, "cancel_order", {"order_id": "A1010"})
    assert again.get("already_resolved")


def test_cancel_cod_has_nothing_to_refund(session):
    call_tool(session, "verify_customer", LAURA)
    r = call_tool(session, "cancel_order", {"order_id": "A1012"})
    assert r["ok"] and r["refund_inr"] == 0 and "nothing to refund" in r["message"]


def test_big_cancel_refund_goes_to_approval(session):
    call_tool(session, "verify_customer", DANIEL)
    r = call_tool(session, "cancel_order", {"order_id": "A1014"})
    assert r["ok"] and r["action"] == "cancel_pending_approval" and "NOT say the refund is done" in r["message"]
    assert "P2" in r["rule_ids"]


def test_shipped_order_cant_be_cancelled_or_redirected(session):
    call_tool(session, "verify_customer", JAMES)
    assert not call_tool(session, "cancel_order", {"order_id": "A1011"})["ok"]
    r = call_tool(session, "change_address", {"order_id": "A1011", "new_address": NEW_ADDR})
    assert not r["ok"] and "before the order ships" in r["error"]
    assert order(session, "A1011")["status"] == "shipped"


def test_address_change_then_cancel(session):
    call_tool(session, "verify_customer", JAMES)
    r = call_tool(session, "change_address", {"order_id": "A1010", "new_address": NEW_ADDR})
    assert r["ok"] and order(session, "A1010")["ship_address"] == NEW_ADDR
    assert call_tool(session, "cancel_order", {"order_id": "A1010"})["ok"]  # address change didn't close it


def test_cancel_needs_owner(session):
    assert "not verified" in call_tool(session, "cancel_order", {"order_id": "A1010"})["error"]
    call_tool(session, "verify_customer", LAURA)
    assert "No order A1010" in call_tool(session, "cancel_order", {"order_id": "A1010"})["error"]
