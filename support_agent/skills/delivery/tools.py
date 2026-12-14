"""Delivery skill tools: get_shipment (read) and report_delivery_issue (opens an investigation)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from ...store.database import connect
from ...tools.guards import (DuplicateAction, already_resolved, error, existing_resolution, owned_order,
                             record_action)
from ...tools.schemas import OrderArgs
from ...tools.session import Session
from ...tools.spec import ToolSpec
from .policy import evaluate_issue


class IssueArgs(OrderArgs):
    issue: Literal["delayed", "not_received", "damaged"] = Field(
        description="delayed (still on the way, past the expected date), not_received (marked delivered "
                    "but the customer doesn't have it) or damaged")
    note: str = Field(default="", max_length=500, description="Short summary for the courier team")


def _shipment(s: Session, order_id: str) -> dict | None:
    with connect(s.db_path) as conn:
        row = conn.execute("SELECT * FROM shipments WHERE order_id = ?", (order_id,)).fetchone()
    return dict(row) if row else None


def get_shipment(s: Session, a: OrderArgs) -> dict:
    order, err = owned_order(s, a.order_id)
    if err:
        return err
    oid, status = order["id"], order["status"]
    if status in ("placed", "packed", "cancelled"):
        return {"ok": True, "order_id": oid, "order_status": status, "shipped": False,
                "placed_on": order["placed_on"],
                "message": f"Not shipped yet (status: {status}). There is no courier or tracking number yet."}
    sh = _shipment(s, oid)
    if sh is None:
        return {"ok": True, "order_id": oid, "order_status": status, "shipped": status != "placed",
                "message": "No shipment record found. Do not guess tracking details; offer a human if needed."}
    days_late = None
    if sh["status"] != "delivered":
        days_late = max(0, (s.today - date.fromisoformat(sh["eta"])).days)
    return {"ok": True, "order_id": oid, "order_status": status, "shipped": True,
            "courier": sh["courier"], "tracking_no": sh["tracking_no"], "shipment_status": sh["status"],
            "shipped_on": sh["shipped_on"], "expected_by": sh["eta"], "days_past_expected": days_late,
            "last_event": sh["last_event"], "last_event_on": sh["last_event_on"],
            "delivered_on": order["delivered_on"]}


def report_delivery_issue(s: Session, a: IssueArgs) -> dict:
    order, err = owned_order(s, a.order_id)
    if err:
        return err
    oid = order["id"]
    d = evaluate_issue(issue=a.issue, order_status=order["status"], shipment=_shipment(s, oid),
                       delivered_on=date.fromisoformat(order["delivered_on"]) if order["delivered_on"] else None,
                       today=s.today)
    if not d.allowed:
        return error(f"Not opened: {d.explanation}", rule_ids=[d.rule_id])
    existing = existing_resolution(s, oid)
    if existing:
        return already_resolved(s, oid, existing)
    try:
        record_action(s, skill="delivery", action="investigate_delivery", reason=a.issue, rule_ids=[d.rule_id],
                      order_id=oid, note=a.note)
    except DuplicateAction:  # another conversation resolved it between the check and the insert
        return already_resolved(s, oid)
    return {"ok": True, "order_id": oid, "action": "investigate_delivery", "rule_ids": [d.rule_id],
            "message": "Delivery investigation opened with the courier team; they will update the customer "
                       "within 48 hours. Nothing has been refunded."}


TOOLS = (
    ToolSpec("get_shipment", "Shipping status for one of the verified customer's orders: courier, tracking "
             "number, expected date, days late, last scan, or 'not shipped yet'.", OrderArgs, get_shipment),
    ToolSpec("report_delivery_issue", "Open a delivery investigation for a late or not-received parcel. "
             "The delivery rules are checked in code. Only call after the customer agrees.",
             IssueArgs, report_delivery_issue, writes=True),
)
