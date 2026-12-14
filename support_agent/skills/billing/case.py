"""Billing in case mode: the payment records and any correction they support right now.

Facts are what get_payments returns (charges, refunds and their status), so refund-status questions
need no further call. Options come from policy.evaluate_duplicate and policy.evaluate_failed_payment
and are carried out by resolve_billing, which re-checks the records. Like the handler, these are
corrections and stay available on an order that already has a resolution. Design: docs/case-file-mode.md.
"""

from __future__ import annotations

from datetime import date

from ...case.model import Option, SkillCase
from ...tools.guards import needs_approval
from ...tools.schemas import OrderArgs
from ...tools.session import Session
from . import policy
from .tools import _already, duplicate_decision, get_payments

REFUND_STATUS_NOTE = ("Give refund status and dates exactly as in the facts; a refund waiting for "
                      "approval is not refunded yet.")
APPROVAL_NOTE = "A refund submitted for human approval is not complete; never say it is done."
INVESTIGATION_NOTE = "A payment investigation refunds nothing by itself; say so."


def build(s: Session, order: dict) -> SkillCase:
    oid, case = order["id"], SkillCase()
    records = get_payments(s, OrderArgs(order_id=oid))
    if not records.get("ok"):
        return case
    case.facts = {k: v for k, v in records.items() if k not in ("ok", "order_id")}
    pays = records["payments"]

    dup = duplicate_decision(s, order, pays)
    if dup.allowed:
        approval = needs_approval(dup.amount)
        summary = (f"Submit a refund of the duplicate charge (Rs {dup.amount:,}) for human approval; the customer "
                   "hears back within 2 business days. It is not refunded until approved." if approval else
                   f"Refund the duplicate charge of Rs {dup.amount:,} to the original payment method "
                   "(3-5 business days).")
        case.options.append(Option(
            id="billing.refund_duplicate", skill="billing", tool="resolve_billing",
            args={"issue": "duplicate_charge"}, summary=summary,
            rule_ids=(dup.rule_id,) + (("P2",) if approval else ()),
            when="the customer was charged more than once", needs_approval=approval, amount_inr=dup.amount))
        if approval:
            case.guidance.append(APPROVAL_NOTE)
    else:
        case.not_available.append(f"Refund for a duplicate charge ({dup.rule_id}): {dup.explanation}")

    failed = policy.evaluate_failed_payment(
        [date.fromisoformat(p["created_on"]) for p in pays if p["status"] == "failed"], s.today)
    if not failed.allowed:
        case.not_available.append(f"Payment investigation for a failed payment ({failed.rule_id}): "
                                  f"{failed.explanation}")
    elif _already(s, oid, "investigate_payment"):  # resolve_billing does nothing new then
        case.not_available.append(f"Payment investigation ({failed.rule_id}): one is already open for this "
                                  "order; the payments team will contact the customer.")
    else:
        case.options.append(Option(
            id="billing.investigate_payment", skill="billing", tool="resolve_billing",
            args={"issue": "failed_payment_debited"},
            summary="Open a payment investigation with the payments team; they contact the customer within "
                    "3 business days. Nothing is refunded yet.",
            rule_ids=(failed.rule_id,), when="a payment failed but the customer says money left their account"))
        case.guidance.append(INVESTIGATION_NOTE)

    if case.facts["refunds"]:
        case.guidance.append(REFUND_STATUS_NOTE)
    return case
