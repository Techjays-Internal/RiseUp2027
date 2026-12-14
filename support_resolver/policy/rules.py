"""Business rules, enforced in code by the action tools whatever the model asks."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

REFUND_WINDOW_DAYS = 30
AUTO_APPROVE_LIMIT = 50.00


@dataclass(frozen=True)
class Eligibility:
    eligible: bool
    reason: str
    max_amount: float


def _delivered_in_window(order: Mapping, today: date, noun: str) -> Eligibility | None:
    """Return an ineligible result if the order is not delivered and within the window, else None."""
    if order["status"] != "delivered" or not order["delivered_date"]:
        return Eligibility(
            False, f"Order is {order['status']}, not delivered; {noun} apply to delivered orders.", 0.0
        )
    days = (today - date.fromisoformat(order["delivered_date"])).days
    if days > REFUND_WINDOW_DAYS:
        return Eligibility(
            False,
            f"Delivered {days} days ago; {noun} are only possible within {REFUND_WINDOW_DAYS} days of delivery.",
            0.0,
        )
    return None


def refund_eligibility(order: Mapping, prior_refunded: float, today: date) -> Eligibility:
    blocked = _delivered_in_window(order, today, "refunds")
    if blocked:
        return blocked
    days = (today - date.fromisoformat(order["delivered_date"])).days
    remaining = round(order["total"] - prior_refunded, 2)
    if remaining <= 0:
        return Eligibility(False, "Order has already been fully refunded.", 0.0)
    return Eligibility(True, f"Delivered {days} days ago, within the {REFUND_WINDOW_DAYS}-day window.", remaining)


def replacement_eligibility(order: Mapping, today: date) -> Eligibility:
    blocked = _delivered_in_window(order, today, "replacements")
    if blocked:
        return blocked
    days = (today - date.fromisoformat(order["delivered_date"])).days
    return Eligibility(True, f"Delivered {days} days ago, within the {REFUND_WINDOW_DAYS}-day window.", order["total"])


def cancellation_eligibility(order: Mapping) -> Eligibility:
    """Placed and shipped orders can be cancelled (a shipped one only with a person's approval, see
    cancellation_needs_review); a delivered order goes the refund route instead."""
    status = order["status"]
    if status == "placed":
        return Eligibility(True, "Order has not shipped yet, so it can be cancelled straight away.", order["total"])
    if status == "shipped":
        return Eligibility(True, "Order has shipped, so a person must approve the cancellation.", order["total"])
    if status == "cancelled":
        return Eligibility(False, "Order is already cancelled.", 0.0)
    return Eligibility(
        False,
        f"Order has been delivered and can no longer be cancelled; "
        f"it can be refunded within {REFUND_WINDOW_DAYS} days of delivery.",
        0.0,
    )


def cancellation_needs_review(order: Mapping) -> bool:
    """Cancelling before shipping is automatic whatever the total; after shipping a person decides."""
    return order["status"] != "placed"


def _items_value(items: list[Mapping], item_ids: list[str] | None, order_total: float) -> float:
    if item_ids is None:
        return order_total
    by_id = {i["id"]: i for i in items}
    unknown = [i for i in item_ids if i not in by_id]
    if unknown:
        raise ValueError(f"Item(s) not in this order: {', '.join(unknown)}")
    return sum(by_id[i]["price"] * by_id[i]["qty"] for i in item_ids)


def refund_amount(
    items: list[Mapping], item_ids: list[str] | None, order_total: float, prior_refunded: float
) -> float:
    amount = _items_value(items, item_ids, order_total)
    return round(max(0.0, min(amount, order_total - prior_refunded)), 2)


def replacement_value(items: list[Mapping], item_ids: list[str] | None) -> float:
    total = sum(i["price"] * i["qty"] for i in items)
    return round(_items_value(items, item_ids, total), 2)


def needs_approval(amount: float) -> bool:
    return round(amount, 2) > AUTO_APPROVE_LIMIT
