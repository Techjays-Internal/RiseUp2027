"""Cancel / modify skill tools: cancel_order and change_address. Rules enforced here in code."""

from __future__ import annotations

from pydantic import Field

from ...store.database import connect
from ...tools.guards import (DuplicateAction, already_resolved, error, existing_resolution, needs_approval,
                             owned_order, record_action, resolution_label)
from ...tools.schemas import OrderArgs
from ...tools.session import Session
from ...tools.spec import ToolSpec
from ...tools.guards import money_out
from . import policy


class CancelArgs(OrderArgs):
    note: str = Field(default="", max_length=500, description="Short reason for the case record")


class AddressArgs(OrderArgs):
    new_address: str = Field(min_length=10, max_length=200,
                             description="Full new delivery address including the 6-digit PIN code")
    note: str = Field(default="", max_length=500, description="Short note for the case record")


def _paid(s: Session, order_id: str) -> int:
    with connect(s.db_path) as conn:
        row = conn.execute("SELECT COALESCE(SUM(amount), 0) AS paid FROM payments "
                           "WHERE order_id = ? AND status = 'captured'", (order_id,)).fetchone()
    # What we still hold: money already sent back (e.g. a duplicate-charge refund) is not refunded again.
    return max(0, int(row["paid"]) - money_out(s, order_id))


def cancel_order(s: Session, a: CancelArgs) -> dict:
    order, err = owned_order(s, a.order_id)
    if err:
        return err
    oid = order["id"]
    existing = existing_resolution(s, oid)
    if existing:
        return already_resolved(s, oid, existing)
    d = policy.can_cancel(order["status"])
    if not d.allowed:
        return error(f"Can't cancel {oid}: {d.explanation}", rule_ids=[d.rule_id])

    refund, refund_text = policy.refund_on_cancel(order["payment_method"], _paid(s, oid))
    status = "pending_approval" if needs_approval(refund) else "done"
    rules = [d.rule_id, "C2"] + (["P2"] if status == "pending_approval" else [])
    try:
        with connect(s.db_path) as conn:  # one transaction: cancelled only if the action is recorded too
            conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (oid,))
            record_action(s, skill="cancel_modify", action="cancel", status=status, reason="customer_request",
                          rule_ids=rules, order_id=oid, amount=refund, note=a.note, conn=conn)
    except DuplicateAction:  # another conversation resolved it first; the cancellation was rolled back
        return already_resolved(s, oid)
    if status == "pending_approval":
        money = (f"The refund of Rs {refund:,} has been submitted for human approval (P2); the customer hears "
                 "back within 2 business days. Do NOT say the refund is done.")
    elif refund:
        money = f"Rs {refund:,} refunded to the original payment method (3-5 business days)."
    else:
        money = refund_text
    return {"ok": True, "order_id": oid, "action": resolution_label("cancel", status), "refund_inr": refund,
            "rule_ids": rules, "message": f"Order {oid} cancelled. {money}"}


def _address_check(s: Session, a: AddressArgs) -> dict | None:
    """Dry run for change_address: the same policy check the handler makes, before anything is prepared."""
    order, err = owned_order(s, a.order_id)
    if err:
        return err
    d = policy.can_change_address(order["status"], a.new_address)
    return None if d.allowed else error(f"Can't change the address of {order['id']}: {d.explanation}",
                                        rule_ids=[d.rule_id])


def change_address(s: Session, a: AddressArgs) -> dict:
    order, err = owned_order(s, a.order_id)
    if err:
        return err
    oid = order["id"]
    d = policy.can_change_address(order["status"], a.new_address)
    if not d.allowed:
        return error(f"Can't change the address of {oid}: {d.explanation}", rule_ids=[d.rule_id])
    with connect(s.db_path) as conn:  # one transaction: the address changes only if the action is recorded
        conn.execute("UPDATE orders SET ship_address = ? WHERE id = ?", (a.new_address.strip(), oid))
        record_action(s, skill="cancel_modify", action="change_address", reason="customer_request",
                      rule_ids=[d.rule_id], order_id=oid, note=f"was: {order['ship_address']}. {a.note}".strip(),
                      resolves=False, conn=conn)  # the order stays open: it can still be cancelled
    return {"ok": True, "order_id": oid, "action": "change_address", "new_address": a.new_address.strip(),
            "message": f"Delivery address for {oid} updated."}


TOOLS = (
    ToolSpec("cancel_order", "Cancel an order that hasn't shipped. Prepaid orders are refunded (large refunds "
             "go for approval). Rules checked in code. Only call after the customer agrees.",
             CancelArgs, cancel_order, writes=True),
    ToolSpec("change_address", "Change the delivery address of an order that hasn't shipped. Needs the full "
             "address with PIN code. Only call after the customer agrees.",
             AddressArgs, change_address, writes=True, check=_address_check),
)
