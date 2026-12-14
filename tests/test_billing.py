"""Billing skill: B1-B4 in code, refund status, duplicate refunds through P2, records beat claims."""

from datetime import date

from support_agent.skills.billing import policy
from support_agent.tools import call_tool

from .conftest import TODAY

JAMES = {"email": "james.walker@example.com", "phone_last4": "3344"}
LAURA = {"email": "laura.bennett@example.com", "phone_last4": "6621"}
DANIEL = {"email": "daniel.hughes@example.com", "phone_last4": "9038"}
OLIVIA = {"email": "olivia.parker@example.com", "phone_last4": "4210"}


def test_policy_rules():
    assert policy.evaluate_duplicate(1899, [1899, 1899], False).amount == 1899
    assert not policy.evaluate_duplicate(1899, [1899], False).allowed            # B4: no duplicate in records
    assert not policy.evaluate_duplicate(1899, [1899, 1899], True).allowed       # only once
    assert not policy.evaluate_failed_payment([date(2026, 11, 24)], TODAY).allowed  # day 7: still wait
    assert policy.evaluate_failed_payment([date(2026, 11, 23)], TODAY).allowed      # day 8: investigate
    assert not policy.evaluate_failed_payment([], TODAY).allowed


def test_get_payments_shows_duplicate_and_refunds(session):
    call_tool(session, "verify_customer", DANIEL)
    r = call_tool(session, "get_payments", {"order_id": "A1015"})
    assert r["ok"] and r["total_charged_inr"] == 3798 and r["charged_more_than_order_inr"] == 1899
    call_tool(session, "verify_customer", OLIVIA)
    r = call_tool(session, "get_payments", {"order_id": "A1017"})
    assert r["refunds"] == [{"for": "refund", "amount_inr": 3499, "status": "done", "on": "2026-11-29",
                             "issued_on": "2026-11-29", "expected_in_account_by": "2026-12-06",
                             "note": r["refunds"][0]["note"]}]


def test_pending_refund_is_flagged_not_refunded(session):
    call_tool(session, "verify_customer", LAURA)
    refund = call_tool(session, "get_payments", {"order_id": "A1018"})["refunds"][0]
    assert refund["status"] == "pending_approval" and "NOT refunded" in refund["note"]
    assert "expected_in_account_by" not in refund


def test_duplicate_refund_once_and_order_stays_open(session):
    call_tool(session, "verify_customer", DANIEL)
    args = {"order_id": "A1015", "issue": "duplicate_charge"}
    r1 = call_tool(session, "resolve_billing", args)
    assert r1["ok"] and r1["action"] == "refund_duplicate" and r1["amount_inr"] == 1899
    assert not call_tool(session, "resolve_billing", args)["ok"]           # never twice
    call_tool(session, "load_skill", {"name": "returns"})
    r = call_tool(session, "resolve_case", {"order_id": "A1015", "reason": "defective", "action": "exchange"})
    assert r["ok"]  # the correction didn't close the order


def test_big_duplicate_goes_to_approval(session):
    call_tool(session, "verify_customer", OLIVIA)
    r = call_tool(session, "resolve_billing", {"order_id": "A1019", "issue": "duplicate_charge"})
    assert r["action"] == "refund_duplicate_pending_approval" and "P2" in r["rule_ids"]


def test_claimed_duplicate_without_records_is_refused(session):
    call_tool(session, "verify_customer", JAMES)
    r = call_tool(session, "resolve_billing", {"order_id": "A1010", "issue": "duplicate_charge"})
    assert not r["ok"] and r["rule_ids"] == ["B4"]


def test_failed_payment_investigation(session):
    call_tool(session, "verify_customer", OLIVIA)
    r = call_tool(session, "resolve_billing", {"order_id": "A1016", "issue": "failed_payment_debited"})
    assert r["ok"] and r["action"] == "investigate_payment"
    again = call_tool(session, "resolve_billing", {"order_id": "A1016", "issue": "failed_payment_debited"})
    assert again.get("already_resolved")
