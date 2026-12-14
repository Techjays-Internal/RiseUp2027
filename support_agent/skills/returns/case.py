"""Returns in case mode: every refund or exchange the returns policy allows for an order right now.

The policy is asked once per customer situation (defective, wrong size, change of mind) and each
allowed action becomes an option that resolve_case carries out, so the handler re-checks everything.
No rule lives here: decisions and their wording come from policy.evaluate. Design: docs/case-file-mode.md.
"""

from __future__ import annotations

from datetime import date, timedelta

from ...case.model import Option, SkillCase
from ...tools.guards import existing_resolution, resolution_label
from ...tools.session import Session
from . import policy
from .tools import _decide

# reason (also the option ID qualifier) -> (the situation in plain words, what a refusal line is about)
SITUATIONS = {
    "defective": ("the item is defective or faulty", "a defective item"),
    "wrong_size": ("the size is wrong", "a wrong size"),
    "changed_mind": ("the customer changed their mind or no longer wants the item", "a change of mind"),
}
ANY_OTHER_REASON = ("the customer changed their mind, no longer wants the item or it does not fit",
                    "a change of mind or wrong size")

SUMMARIES = {
    "refund": "Refund Rs {amount:,} to the original payment method (3-5 business days).",
    "refund_approval": "Submit a refund of Rs {amount:,} for human approval; the customer hears back "
                       "within 2 business days. It is not refunded until approved.",
    "exchange": "Create a replacement order; it ships within 2 days at no cost.",
}

SIZE_NOTE = ("For a size exchange, put any size the customer mentions in the note; don't wait for a "
             "size, the warehouse confirms it with the customer.")
APPROVAL_NOTE = "A refund submitted for human approval is not a completed refund; never say it is done."
NOT_COVERED = "Problems the returns rules don't cover go to a person with escalate (R6)."


def _until(order: dict, window_days: int | None) -> str:
    """Last day the option can be chosen: delivery date + the policy window (so the agent can say it)."""
    if not window_days:
        return ""
    return (date.fromisoformat(order["delivered_on"]) + timedelta(days=window_days)).isoformat()


def build(s: Session, order: dict) -> SkillCase:
    if order["status"] != "delivered":  # the handlers refuse returns before delivery
        return SkillCase(not_available=[
            f"Return, refund or exchange (R2): the order is not delivered (status: {order['status']}); "
            "returns start after delivery."])
    existing = existing_resolution(s, order["id"])
    if existing:  # resolve_case does nothing new on a resolved order
        return SkillCase(not_available=[
            "Refund or exchange (P2): this order already has a resolution "
            f"({resolution_label(existing['action'], existing['status'])}); only one is allowed per order."])

    decisions = {reason: _decide(s, order, reason) for reason in SITUATIONS}
    wording = dict(SITUATIONS)
    if decisions["wrong_size"] == decisions["changed_mind"]:  # the policy treats them alike for this order
        del decisions["wrong_size"]
        wording["changed_mind"] = ANY_OTHER_REASON

    case = SkillCase()
    for reason, d in decisions.items():
        when, about = wording[reason]
        rules = ", ".join(d.rule_ids)
        if not d.allowed:
            case.not_available.append(f"Refund or exchange for {about} ({rules}): {d.explanation}")
            continue
        for action in policy.ACTIONS:
            if action not in d.allowed:
                case.not_available.append(f"{action.capitalize()} for {about} ({rules}): not offered. {d.explanation}")
                continue
            approval = action == "refund" and d.refund_needs_approval
            amount = order["amount"] if action == "refund" else 0
            case.options.append(Option(
                id=f"returns.{action}.{reason}", skill="returns", tool="resolve_case",
                args={"reason": reason, "action": action},
                summary=SUMMARIES["refund_approval" if approval else action].format(amount=amount),
                rule_ids=tuple(d.rule_ids), when=when, needs_approval=approval, amount_inr=amount,
                until=_until(order, d.windows.get(action))))

    if any(o.id == "returns.exchange.wrong_size" for o in case.options):
        case.guidance.append(SIZE_NOTE)
    if any(o.needs_approval for o in case.options):
        case.guidance.append(APPROVAL_NOTE)
    case.guidance.append(NOT_COVERED)
    return case
