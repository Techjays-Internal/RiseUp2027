"""Cancellation and order-change rules as code. Rule IDs match docs/policies/cancel_modify.md."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ... import policy_values


def _changeable() -> tuple[str, ...]:
    """C1, C3: the statuses before the courier has the order (policy_values.toml, [cancel_modify])."""
    return tuple(policy_values.value("cancel_modify", "changeable_statuses"))


def _pin_digits() -> int:
    """C3: an Indian address needs a 6-digit PIN code (policy_values.toml, [cancel_modify])."""
    return policy_values.value("cancel_modify", "pin_code_digits")


@dataclass
class ChangeDecision:
    allowed: bool
    rule_id: str
    explanation: str


def can_cancel(status: str) -> ChangeDecision:
    if status in _changeable():
        return ChangeDecision(True, "C1", f"Status '{status}': not shipped yet, so it can be cancelled.")
    if status == "shipped":
        return ChangeDecision(False, "C1", "Already shipped, so it can't be cancelled. Once delivered, "
                                           "the returns policy applies (load the returns skill then).")
    if status == "delivered":
        return ChangeDecision(False, "C1", "Already delivered: cancellation no longer applies. Use the returns "
                                           "skill for a return.")
    return ChangeDecision(False, "C1", "This order is already cancelled.")


def refund_on_cancel(payment_method: str, paid: int) -> tuple[int, str]:
    """C2: prepaid orders get back what was captured; cash on delivery has nothing to refund."""
    if payment_method == "cod" or paid <= 0:
        return 0, "Cash on delivery: nothing was paid, so there is nothing to refund."
    return paid, f"Prepaid: Rs {paid:,} goes back to the original payment method."


def can_change_address(status: str, new_address: str) -> ChangeDecision:
    if status not in _changeable():
        return ChangeDecision(False, "C3", f"Status '{status}': the address can only be changed before the "
                                           "order ships.")
    digits = _pin_digits()
    if not re.search(rf"\b\d{{{digits}}}\b", new_address):
        return ChangeDecision(False, "C3", f"The new address needs a {digits}-digit PIN code. Ask the customer for "
                                           "the full address.")
    return ChangeDecision(True, "C3", "Not shipped yet: the delivery address can be changed.")
