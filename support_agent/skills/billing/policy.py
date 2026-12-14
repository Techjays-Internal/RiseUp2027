"""Payments and billing rules as code. Rule IDs match docs/policies/billing.md."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from ... import policy_values


def _days(key: str) -> int:
    """The numbers live in support_agent/policy_values.toml ([billing]), read when a rule decides:
    bank_reversal_days (B2: banks reverse a failed attempt's hold within this many days) and
    refund_arrival_days (B3: 3-5 business days, about 7 calendar days)."""
    return policy_values.value("billing", key)


@dataclass
class BillingDecision:
    allowed: bool
    rule_id: str
    explanation: str
    amount: int = 0


def duplicate_amount(order_amount: int, captured: list[int]) -> int:
    """B1: how much was captured beyond the order amount (0 if none)."""
    return max(0, sum(captured) - order_amount)


def evaluate_duplicate(order_amount: int, captured: list[int], already_refunded: bool) -> BillingDecision:
    extra = duplicate_amount(order_amount, captured)
    if already_refunded:
        return BillingDecision(False, "B1", "The duplicate charge on this order was already refunded.")
    if extra <= 0:
        return BillingDecision(False, "B4", f"Our records show {len(captured)} successful charge(s) totalling "
                                            f"Rs {sum(captured):,} for an order of Rs {order_amount:,}: no duplicate. "
                                            "Customer claims don't override payment records; offer a human if they "
                                            "have proof from their bank.")
    return BillingDecision(True, "B1", f"Charged Rs {extra:,} more than the order amount: refund the duplicate.",
                           amount=extra)


def evaluate_failed_payment(failed_on: list[date], today: date) -> BillingDecision:
    if not failed_on:
        return BillingDecision(False, "B4", "No failed payment attempt is recorded for this order.")
    days = (today - max(failed_on)).days
    window = _days("bank_reversal_days")
    if days <= window:
        return BillingDecision(False, "B2", f"The failed attempt was {days} days ago. Banks release the money from "
                                            f"a failed attempt within {window} days; ask the customer to "
                                            "wait until then.")
    return BillingDecision(True, "B2", f"The failed attempt was {days} days ago, past the {window}-day "
                                       "bank reversal window: open a payment investigation.")


def refund_eta(issued_on: date) -> date:
    return issued_on + timedelta(days=_days("refund_arrival_days"))
