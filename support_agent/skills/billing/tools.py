"""Billing skill tools: get_payments (read: charges, refunds and their status) and resolve_billing."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from ...store.database import connect
from ...tools.guards import error, needs_approval, owned_order, record_action, resolution_label
from ...tools.schemas import OrderArgs
from ...tools.session import Session
from ...tools.spec import ToolSpec
from . import policy

MONEY_ACTIONS = ("refund", "cancel", "refund_duplicate")


class BillingArgs(OrderArgs):
    issue: Literal["duplicate_charge", "failed_payment_debited"] = Field(
        description="duplicate_charge (charged more than once) or failed_payment_debited (a payment failed "
                    "but the customer says money left their account)")
    note: str = Field(default="", max_length=500, description="Short summary for the case record")


def _payments(s: Session, oid: str) -> list[dict]:
    with connect(s.db_path) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT amount, status, method, reference, created_on FROM payments WHERE order_id = ? ORDER BY id",
            (oid,))]


def _refunds(s: Session, oid: str) -> list[dict]:
    with connect(s.db_path) as conn:
        rows = [dict(r) for r in conn.execute(
            f"SELECT action, status, amount, date(created_at) AS on_date, date(decided_at) AS decided_on "
            f"FROM actions WHERE order_id = ? "
            f"AND amount > 0 AND action IN ({','.join('?' * len(MONEY_ACTIONS))}) ORDER BY id",
            (oid, *MONEY_ACTIONS))]
    out = []
    for r in rows:
        item = {"for": r["action"], "amount_inr": r["amount"], "status": r["status"], "on": r["on_date"]}
        if r["status"] in ("done", "approved"):
            issued = r["decided_on"] if r["status"] == "approved" and r["decided_on"] else r["on_date"]
            item["issued_on"] = issued
            item["expected_in_account_by"] = policy.refund_eta(date.fromisoformat(issued)).isoformat()
            item["note"] = ("Approved and issued; " if r["status"] == "approved" else "Issued; ") + \
                "refunds take 3-5 business days to reach the original payment method."
        elif r["status"] == "pending_approval":
            item["note"] = "Waiting for human approval (decision within 2 business days). NOT refunded yet."
        elif r["status"] == "rejected":
            item["note"] = "The refund request was rejected after review; offer a human if the customer disagrees."
        out.append(item)
    return out


def get_payments(s: Session, a: OrderArgs) -> dict:
    order, err = owned_order(s, a.order_id)
    if err:
        return err
    oid = order["id"]
    pays = _payments(s, oid)
    captured = [p["amount"] for p in pays if p["status"] == "captured"]
    return {"ok": True, "order_id": oid, "order_amount_inr": order["amount"],
            "payment_method": order["payment_method"], "payments": pays,
            "total_charged_inr": sum(captured),
            "charged_more_than_order_inr": policy.duplicate_amount(order["amount"], captured),
            "refunds": _refunds(s, oid)}


def _already(s: Session, oid: str, action: str) -> bool:
    with connect(s.db_path) as conn:
        return conn.execute("SELECT 1 FROM actions WHERE order_id = ? AND action = ?", (oid, action)).fetchone() is not None


def resolve_billing(s: Session, a: BillingArgs) -> dict:
    order, err = owned_order(s, a.order_id)
    if err:
        return err
    oid = order["id"]
    pays = _payments(s, oid)
    if a.issue == "duplicate_charge":
        d = policy.evaluate_duplicate(order["amount"], [p["amount"] for p in pays if p["status"] == "captured"],
                                      already_refunded=_already(s, oid, "refund_duplicate"))
        if not d.allowed:
            return error(f"No refund: {d.explanation}", rule_ids=[d.rule_id])
        status = "pending_approval" if needs_approval(d.amount) else "done"
        rules = [d.rule_id] + (["P2"] if status == "pending_approval" else [])
        # A correction, not a resolution: the order can still be returned later.
        record_action(s, skill="billing", action="refund_duplicate", status=status, reason=a.issue,
                      rule_ids=rules, order_id=oid, amount=d.amount, note=a.note, resolves=False)
        msg = (f"Refund of the duplicate charge (Rs {d.amount:,}) submitted for human approval (P2); the customer "
               "hears back within 2 business days. Do NOT say the refund is done." if status == "pending_approval"
               else f"Duplicate charge of Rs {d.amount:,} refunded to the original payment method (3-5 business days).")
        return {"ok": True, "order_id": oid, "action": resolution_label("refund_duplicate", status),
                "amount_inr": d.amount, "rule_ids": rules, "message": msg}

    d = policy.evaluate_failed_payment([date.fromisoformat(p["created_on"]) for p in pays if p["status"] == "failed"],
                                       s.today)
    if not d.allowed:
        return error(f"Not opened: {d.explanation}", rule_ids=[d.rule_id])
    if _already(s, oid, "investigate_payment"):
        return {"ok": True, "already_resolved": True, "order_id": oid,
                "message": "A payment investigation is already open for this order; nothing new was done."}
    record_action(s, skill="billing", action="investigate_payment", reason=a.issue, rule_ids=[d.rule_id],
                  order_id=oid, note=a.note, resolves=False)
    return {"ok": True, "order_id": oid, "action": "investigate_payment", "rule_ids": [d.rule_id],
            "message": "Payment investigation opened with the payments team; they will contact the customer "
                       "within 3 business days. Nothing has been refunded yet."}


TOOLS = (
    ToolSpec("get_payments", "Payments for one of the verified customer's orders: every charge (captured or "
             "failed), the total charged vs the order amount, and refunds with their status and expected date.",
             OrderArgs, get_payments),
    ToolSpec("resolve_billing", "Fix a billing problem: refund a duplicate charge that the payment records "
             "confirm, or open a payment investigation. Rules checked in code. Only call after the customer agrees.",
             BillingArgs, resolve_billing, writes=True),
)
