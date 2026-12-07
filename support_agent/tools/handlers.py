"""Shared tools every conversation has: verify_customer, get_order, load_skill, escalate.
Skill tools live in support_agent/skills/<name>/tools.py."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, create_model

from ..skills import MAX_ACTIVE, SKILLS
from ..store.database import connect
from .guards import DuplicateAction, error, existing_resolution, owned_order, record_action
from .schemas import EscalateArgs, OrderArgs, VerifyArgs
from .session import Session

MAX_VERIFY_ATTEMPTS = 3

# load_skill only accepts registered skill names (the schema enum lists them for the model).
LoadSkillArgs: type[BaseModel] = create_model(
    "LoadSkillArgs",
    name=(Literal[tuple(SKILLS)], Field(description="Skill to load: " + ", ".join(SKILLS),
                                        json_schema_extra={"enum": list(SKILLS)})),
)


def verify_customer(s: Session, a: VerifyArgs) -> dict:
    if s.failed_verifications >= MAX_VERIFY_ATTEMPTS:
        return error("Too many failed verification attempts. Do not try again; "
                     "offer to hand the customer over to a human.")
    with connect(s.db_path) as conn:
        row = conn.execute("SELECT id, name, phone FROM customers WHERE lower(email) = lower(?)",
                           (a.email.strip(),)).fetchone()
        if row is None or not row["phone"].replace(" ", "").endswith(a.phone_last4):
            s.failed_verifications += 1
            return error("Verification failed: the email and phone digits do not match our records. "
                         "Do not reveal any order details. Ask the customer to re-check them.",
                         attempts_left=MAX_VERIFY_ATTEMPTS - s.failed_verifications)
        orders = conn.execute(
            """SELECT o.id, p.name AS product, o.status, o.delivered_on FROM orders o
               JOIN products p ON p.sku = o.sku WHERE o.customer_id = ? ORDER BY o.id""",
            (row["id"],)).fetchall()
    s.verified_customer_id = row["id"]
    return {"ok": True, "verified": True, "customer_id": row["id"], "name": row["name"],
            "orders": [dict(o) for o in orders]}


def get_order(s: Session, a: OrderArgs) -> dict:
    order, err = owned_order(s, a.order_id)
    if err:
        return err
    delivered = order["delivered_on"]
    return {"ok": True, "order_id": order["id"], "product": order["product"],
            "category": order["category"], "amount_inr": order["amount"], "status": order["status"],
            "placed_on": order["placed_on"], "delivered_on": delivered,
            "days_since_delivery": (s.today - date.fromisoformat(delivered)).days if delivered else None,
            "payment_method": order["payment_method"], "ship_address": order["ship_address"],
            "opened": bool(order["opened"]), "replacement_in_stock": bool(order["in_stock"]),
            "already_resolved": existing_resolution(s, order["id"])}


def load_skill(s: Session, a: BaseModel) -> dict:
    name = a.name
    if name in s.active_skills:
        s.active_skills.remove(name)
    s.active_skills.append(name)
    unloaded = s.active_skills[:-MAX_ACTIVE]
    del s.active_skills[:-MAX_ACTIVE]
    s.tracer.log("skill_loaded", skill=name, active=list(s.active_skills), unloaded=unloaded)
    return {"ok": True, "skill": name, "active_skills": list(s.active_skills),
            "tools_now_available": [t.name for t in SKILLS[name].tools],
            "message": f"Skill '{name}' loaded; its instructions are now in your system prompt."}


def escalate(s: Session, a: EscalateArgs) -> dict:
    """P4: handing over to a human is always allowed, with or without an order."""
    oid = None
    if a.order_id:
        order, err = owned_order(s, a.order_id)
        if err:
            return err
        oid = order["id"]
    # P4: a handoff is always recorded. On an order that already has a resolution (even a rejected
    # request) it is a follow-up for the person, and does not replace that resolution.
    follow_up = bool(oid and existing_resolution(s, oid))
    skill = s.active_skills[-1] if s.active_skills else ""
    try:
        record_action(s, skill=skill, action="escalate", reason=a.topic, rule_ids=["P4"], order_id=oid,
                      note=a.summary, resolves=not follow_up)
    except DuplicateAction:  # resolved by another conversation between the check and the insert
        record_action(s, skill=skill, action="escalate", reason=a.topic, rule_ids=["P4"], order_id=oid,
                      note=a.summary, resolves=False)
    return {"ok": True, "action": "escalate", "order_id": oid,
            "message": "Case handed to a human support specialist, who will contact the customer "
                       "within 24 hours."}
