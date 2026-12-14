"""Returns skill tools: check_policy and resolve_case. The policy is enforced here in code."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from ...tools.guards import (DuplicateAction, already_resolved, error, existing_resolution, needs_approval,
                             owned_order, record_action, resolution_label)
from ...tools.schemas import OrderArgs
from ...tools.session import Session
from ...tools.spec import ToolSpec
from . import policy

Reason = Literal["changed_mind", "wrong_size", "defective", "not_delivered", "other"]


class PolicyArgs(OrderArgs):
    reason: Reason = Field(description="Why the customer wants to return: changed_mind, wrong_size, "
                                       "defective, not_delivered or other")


class ResolveArgs(PolicyArgs):
    action: Literal["refund", "exchange"] = Field(description="refund, or exchange (replacement / new size)")
    note: str = Field(default="", max_length=500, description="Short summary for the case record")


def _decide(s: Session, order: dict, reason: str) -> policy.Decision:
    return policy.evaluate(category=order["category"], amount=order["amount"],
                           delivered_on=date.fromisoformat(order["delivered_on"]),
                           opened=bool(order["opened"]), in_stock=bool(order["in_stock"]),
                           reason=reason, today=s.today)


NOT_DELIVERED = ("Order {oid} has not been delivered yet (status: {status}); returns start after delivery. "
                 "For cancelling or changing it, or for its delivery status, load the matching skill.")


def _delivered_order(s: Session, order_id: str) -> tuple[dict | None, dict | None]:
    order, err = owned_order(s, order_id)
    if not err and order["status"] != "delivered":
        return None, error(NOT_DELIVERED.format(oid=order["id"], status=order["status"]))
    return order, err


def check_policy(s: Session, a: PolicyArgs) -> dict:
    order, err = _delivered_order(s, a.order_id)
    if err:
        return err
    return {"ok": True, "order_id": order["id"], "reason": a.reason,
            **_decide(s, order, a.reason).as_dict(),
            "note": "Handing over to a human (the escalate tool) is always available."}


RESOLUTION_MESSAGES = {
    "refund": "Refund of Rs {amount:,} issued to the original payment method (3-5 business days).",
    "refund_pending_approval": "Refund of Rs {amount:,} submitted for human approval (policy R5). "
                               "The customer will hear back within 2 business days. "
                               "Do NOT say the refund is done.",
    "exchange": "Replacement order created; it ships within 2 days at no cost.",
}


def resolve_case(s: Session, a: ResolveArgs) -> dict:
    order, err = _delivered_order(s, a.order_id)
    if err:
        return err
    oid = order["id"]
    existing = existing_resolution(s, oid)
    if existing:  # one resolution per order: no double refunds
        return already_resolved(s, oid, existing)

    d = _decide(s, order, a.reason)
    if a.action not in d.allowed:
        return error(f"Policy does not allow '{a.action}' for {oid}: {d.explanation}",
                     allowed_actions=d.allowed, rule_ids=d.rule_ids)
    amount, status = 0, "done"
    if a.action == "refund":
        amount = order["amount"]
        if needs_approval(amount):
            status = "pending_approval"

    try:
        record_action(s, skill="returns", action=a.action, status=status, reason=a.reason,
                      rule_ids=d.rule_ids, order_id=oid, amount=amount, note=a.note)
    except DuplicateAction:  # another conversation resolved it between the check and the insert
        return already_resolved(s, oid)
    label = resolution_label(a.action, status)
    return {"ok": True, "order_id": oid, "action": label, "amount_inr": amount,
            "rule_ids": d.rule_ids, "message": RESOLUTION_MESSAGES[label].format(amount=amount)}


TOOLS = (
    ToolSpec("check_policy", "Check what the returns policy allows for an order and reason. "
             "Call before offering or doing anything.", PolicyArgs, check_policy),
    ToolSpec("resolve_case", "Carry out a return: refund or exchange. The policy is re-checked; "
             "disallowed actions are refused. Only call after the customer agrees.",
             ResolveArgs, resolve_case, writes=True),
)
