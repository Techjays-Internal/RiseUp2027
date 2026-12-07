"""Delivery in case mode: the shipment facts and any delivery investigation the rules allow right now.

Facts are what get_shipment returns, so "where is my order" needs no further call. Options come from
policy.evaluate_issue and are carried out by report_delivery_issue, which re-checks the rules.
Design: docs/case-file-mode.md.
"""

from __future__ import annotations

from datetime import date

from ...case.model import Option, SkillCase
from ...store.evidence import has_evidence
from ...tools.guards import existing_resolution, resolution_label
from ...tools.schemas import OrderArgs
from ...tools.session import Session
from .policy import evaluate_issue
from .tools import _shipment, get_shipment

# issue (also the option ID qualifier) -> (the situation in plain words, what a refusal line is about)
SITUATIONS = {
    "delayed": ("the parcel is still on the way and late", "a late parcel"),
    "not_received": ("the parcel is marked delivered but the customer does not have it",
                     "a parcel marked delivered but not received"),
}
SUMMARY = ("Open a delivery investigation with the courier team; they update the customer within "
           "48 hours. Nothing is refunded.")

TRACKING_NOTE = ("Give the status, courier, tracking number and expected date exactly as in the facts; "
                 "never make up tracking details.")
DAMAGED_NOTE = "Damaged or faulty on arrival is a return for a defect (D4): use the returns options."
CLAIM_INSTEAD = ("Plain courier investigation for a parcel marked delivered but not received (K1): this order "
                 "has evidence on file, so the claim is investigated on that evidence instead (see claims).")


def build(s: Session, order: dict) -> SkillCase:
    oid = order["id"]
    shipment = get_shipment(s, OrderArgs(order_id=oid))
    case = SkillCase(guidance=[TRACKING_NOTE])
    if shipment.get("ok"):
        case.facts = {k: v for k, v in shipment.items() if k not in ("ok", "order_id")}

    existing = existing_resolution(s, oid)
    if existing:  # report_delivery_issue does nothing new on a resolved order
        case.not_available.append(
            "Delivery investigation (P2): this order already has a resolution "
            f"({resolution_label(existing['action'], existing['status'])}); only one is allowed per order.")
        return case

    # Only one of the two questions makes sense for an order: late while on the way, missing once delivered.
    relevant = "not_received" if order["status"] == "delivered" else "delayed"
    delivered_on = date.fromisoformat(order["delivered_on"]) if order["delivered_on"] else None
    disputed = has_evidence(s.db_path, oid)  # the claims skill investigates these on the evidence instead
    for issue, (when, about) in SITUATIONS.items():
        if issue == "not_received" and disputed:
            case.not_available.append(CLAIM_INSTEAD)
            continue
        d = evaluate_issue(issue=issue, order_status=order["status"], shipment=_shipment(s, oid),
                           delivered_on=delivered_on, today=s.today)
        if d.allowed:
            case.options.append(Option(
                id=f"delivery.investigate.{issue}", skill="delivery", tool="report_delivery_issue",
                args={"issue": issue}, summary=SUMMARY, rule_ids=(d.rule_id,), when=when))
        elif issue == relevant:
            case.not_available.append(f"Delivery investigation for {about} ({d.rule_id}): {d.explanation}")
    if order["status"] == "delivered":
        case.guidance.append(DAMAGED_NOTE)
    return case
