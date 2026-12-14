"""Delivery skill: rules in code (D1-D4) and the two tools, no LLM."""

from datetime import date

from support_agent.skills.delivery.policy import evaluate_issue
from support_agent.tools import call_tool

from .conftest import TODAY

JAMES = {"email": "james.walker@example.com", "phone_last4": "3344"}
LAURA = {"email": "laura.bennett@example.com", "phone_last4": "6621"}
JESSICA = {"email": "jessica.turner@example.com", "phone_last4": "7093"}


def ship(eta, status="in_transit"):
    return {"eta": eta, "status": status}


def test_late_only_after_grace_days():
    def decide(eta):
        return evaluate_issue(issue="delayed", order_status="shipped", shipment=ship(eta), delivered_on=None,
                              today=TODAY).allowed
    assert decide("2026-11-27") is True    # 4 days late
    assert decide("2026-11-28") is False   # 3 days late: boundary, not yet
    assert decide("2026-12-03") is False   # not due yet


def test_not_received_window_and_damaged_goes_to_returns():
    nr = lambda d: evaluate_issue(issue="not_received", order_status="delivered", shipment=ship("x", "delivered"),  # noqa: E731
                                  delivered_on=d, today=TODAY)
    assert nr(date(2026, 11, 24)).allowed is True      # day 7
    assert nr(date(2026, 11, 23)).allowed is False     # day 8
    dmg = evaluate_issue(issue="damaged", order_status="delivered", shipment=None, delivered_on=None, today=TODAY)
    assert not dmg.allowed and "returns" in dmg.explanation and dmg.rule_id == "D4"
    unshipped = evaluate_issue(issue="delayed", order_status="placed", shipment=None, delivered_on=None, today=TODAY)
    assert not unshipped.allowed


def test_get_shipment_in_transit_and_not_shipped(session):
    call_tool(session, "verify_customer", JAMES)
    r = call_tool(session, "get_shipment", {"order_id": "A1011"})
    assert r["ok"] and r["courier"] == "BlueDart" and r["expected_by"] == "2026-12-03" and r["days_past_expected"] == 0
    r = call_tool(session, "get_shipment", {"order_id": "A1010"})
    assert r["ok"] and r["shipped"] is False and "tracking_no" not in r


def test_get_shipment_needs_owner(session):
    assert "not verified" in call_tool(session, "get_shipment", {"order_id": "A1011"})["error"]
    call_tool(session, "verify_customer", JAMES)
    assert "No order A1013" in call_tool(session, "get_shipment", {"order_id": "A1013"})["error"]


def test_investigation_opened_once_and_refused_when_not_late(session):
    call_tool(session, "verify_customer", LAURA)
    args = {"order_id": "A1013", "issue": "delayed"}
    r1 = call_tool(session, "report_delivery_issue", args)
    r2 = call_tool(session, "report_delivery_issue", args)
    assert r1["ok"] and r1["action"] == "investigate_delivery" and r2.get("already_resolved")
    call_tool(session, "verify_customer", JAMES)
    r = call_tool(session, "report_delivery_issue", {"order_id": "A1011", "issue": "delayed"})
    assert not r["ok"] and "2026-12-03" in r["error"]


def test_not_received_recent_delivery(session):
    call_tool(session, "verify_customer", JESSICA)
    r = call_tool(session, "report_delivery_issue", {"order_id": "A1009", "issue": "not_received"})
    assert r["ok"] and r["rule_ids"] == ["D3"]
