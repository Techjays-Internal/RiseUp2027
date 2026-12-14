"""Cancel / modify in case mode: whether the order can be cancelled or re-addressed right now.

Decisions come from policy.can_cancel, policy.refund_on_cancel and policy.can_change_address; the
options are carried out by cancel_order and change_address, which re-check them. Like the handlers,
cancelling is closed by an existing resolution and an address change is not. Design: docs/case-file-mode.md.
"""

from __future__ import annotations

from ...case.model import Option, SkillCase
from ...tools.guards import existing_resolution, needs_approval, resolution_label
from ...tools.session import Session
from . import policy
from .tools import _paid

# A well-formed address, so can_change_address answers for the order's status alone; the customer's
# real address is checked by the handler when the option is carried out.
PROBE_ADDRESS = "1 Sample Street, Sample City 000000"

APPROVAL_NOTE = ("A cancellation refund submitted for human approval is not complete; the order is "
                 "cancelled but never say the refund is done.")
MONEY_NOTE = "Before cancelling, tell the customer what happens to their money."
ADDRESS_NOTE = ("For an address change, get the full new address including the 6-digit PIN code and "
                "read it back before confirming.")


def _first_sentence(text: str) -> str:
    """The decision itself; the rest of a refusal points at skills, which case mode does not load."""
    return text.split(". ")[0].rstrip(".") + "."


def build(s: Session, order: dict) -> SkillCase:
    oid, case = order["id"], SkillCase()

    existing = existing_resolution(s, oid)
    cancel = policy.can_cancel(order["status"])
    if existing:  # cancel_order does nothing new on a resolved order
        case.not_available.append(
            "Cancelling (P2): this order already has a resolution "
            f"({resolution_label(existing['action'], existing['status'])}); only one is allowed per order.")
    elif cancel.allowed:
        refund, refund_text = policy.refund_on_cancel(order["payment_method"], _paid(s, oid))
        approval = needs_approval(refund)
        money = (f"The refund of Rs {refund:,} is submitted for human approval; the customer hears back within "
                 "2 business days. It is not refunded until approved." if approval else refund_text)
        case.options.append(Option(
            id="cancel_modify.cancel", skill="cancel_modify", tool="cancel_order", args={},
            summary=f"Cancel the order. {money}", rule_ids=(cancel.rule_id, "C2") + (("P2",) if approval else ()),
            when="the customer wants to cancel the order", needs_approval=approval, amount_inr=refund))
        case.guidance.append(APPROVAL_NOTE if approval else MONEY_NOTE)
    else:
        case.not_available.append(f"Cancelling ({cancel.rule_id}): {_first_sentence(cancel.explanation)}")

    address = policy.can_change_address(order["status"], PROBE_ADDRESS)
    if address.allowed:
        case.options.append(Option(
            id="cancel_modify.change_address", skill="cancel_modify", tool="change_address", args={},
            summary="Change the delivery address. The order stays open and can still be cancelled.",
            rule_ids=(address.rule_id,), when="the customer wants it delivered to a different address",
            requires=("new_address",)))
        case.guidance.append(ADDRESS_NOTE)
    else:
        case.not_available.append(f"Changing the delivery address ({address.rule_id}): {address.explanation}")
    return case
