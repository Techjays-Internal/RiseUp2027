"""Delivery rules as code. Rule IDs match docs/policies/delivery.md."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

LATE_GRACE_DAYS = 3        # D2: late means more than this many days past the ETA
NOT_RECEIVED_WINDOW = 7    # D3: "delivered but not received" claims within this many days of delivery


@dataclass
class IssueDecision:
    allowed: bool
    rule_id: str
    explanation: str


def evaluate_issue(*, issue: str, order_status: str, shipment: dict | None, delivered_on: date | None,
                   today: date) -> IssueDecision:
    if issue == "damaged":
        return IssueDecision(False, "D4", "Damaged or faulty items are a returns matter: load the returns "
                                          "skill and check the policy with reason 'defective'.")
    if issue == "delayed":
        if order_status in ("placed", "packed"):
            return IssueDecision(False, "D2", f"The order has not shipped yet (status: {order_status}); "
                                              "there is no delivery to investigate.")
        if order_status == "delivered" or shipment is None or shipment["status"] == "delivered":
            return IssueDecision(False, "D2", "The courier shows this order as delivered. If the customer "
                                              "didn't receive it, use issue 'not_received'.")
        late = (today - date.fromisoformat(shipment["eta"])).days
        if late > LATE_GRACE_DAYS:
            return IssueDecision(True, "D2", f"{late} days past the expected date ({shipment['eta']}): "
                                             "a delivery investigation can be opened.")
        return IssueDecision(False, "D2", f"Expected by {shipment['eta']}; it only counts as late more than "
                                          f"{LATE_GRACE_DAYS} days after that.")
    if issue == "not_received":
        if order_status != "delivered" or delivered_on is None:
            return IssueDecision(False, "D3", "The order is not marked delivered yet; check its status instead.")
        days = (today - delivered_on).days
        if days <= NOT_RECEIVED_WINDOW:
            return IssueDecision(True, "D3", f"Marked delivered {days} days ago and not received: "
                                             "a delivery investigation can be opened.")
        return IssueDecision(False, "D3", f"Marked delivered {days} days ago, past the {NOT_RECEIVED_WINDOW}-day "
                                          "window for investigations; offer a human (escalate).")
    return IssueDecision(False, "D0", f"Unknown issue '{issue}'.")
