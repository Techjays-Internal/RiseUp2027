"""Platform guards every skill uses: identity and ownership, one resolution per order, money limits,
and the single place that writes to the actions table. Rules in docs/policies/platform.md."""

from __future__ import annotations

import sqlite3
from typing import Any

from .. import policy_values
from ..store.database import connect
from .session import Session

# P2: money out above this needs a human. The number lives in support_agent/policy_values.toml; this
# name stays for importers. needs_approval reads the loaded value itself.
APPROVAL_LIMIT: int = policy_values.value("platform", "approval_limit_inr")


def error(message: str, **extra: Any) -> dict:
    """Errors are plain instructions the model can act on, never stack traces."""
    return {"ok": False, "error": message, **extra}


NOT_VERIFIED = ("Customer is not verified. Ask for their email and the last 4 digits "
                "of their phone number, then call verify_customer.")


def owned_order(s: Session, order_id: str) -> tuple[dict | None, dict | None]:
    """P1: return (order, None) or (None, error). Never reveals other customers' orders."""
    if not s.verified_customer_id:
        return None, error(NOT_VERIFIED)
    with connect(s.db_path) as conn:
        row = conn.execute(
            """SELECT o.*, p.name AS product, p.category, p.in_stock
               FROM orders o JOIN products p ON p.sku = o.sku
               WHERE o.id = ? AND o.customer_id = ?""",
            (order_id.upper(), s.verified_customer_id)).fetchone()
    if row is None:
        return None, error(f"No order {order_id.upper()} found for this customer. "
                           "Ask the customer to check the order ID.")
    return dict(row), None


def resolution_label(action: str, status: str) -> str:
    """One word for an action and its status, e.g. refund + pending_approval -> refund_pending_approval."""
    return action if status in ("done", "") else f"{action}_{status}"


def existing_resolution(s: Session, order_id: str) -> dict | None:
    """The first resolution recorded for an order, if any (one resolution per order, across all skills).
    Actions that don't close the order (resolves = 0, e.g. an address change) don't count."""
    with connect(s.db_path) as conn:
        row = conn.execute("SELECT action, status, amount, created_at FROM actions WHERE order_id = ? "
                           "AND resolves = 1 ORDER BY id LIMIT 1", (order_id,)).fetchone()
    return dict(row) if row else None


ALREADY_RESOLVED = "This order already has a resolution; nothing new was done."


def already_resolved(s: Session, order_id: str, existing: dict | None = None) -> dict:
    """What every write tool returns when the order already has its one resolution."""
    existing = existing or existing_resolution(s, order_id) or {}
    return {"ok": True, "already_resolved": True, "order_id": order_id, **existing, "message": ALREADY_RESOLVED}


class DuplicateAction(Exception):
    """The database refused an action it allows once per order: a second resolution (resolves = 1), or a
    second billing correction of the same kind. Another conversation got there first; nothing was written."""

    def __init__(self, order_id: str, action: str):
        super().__init__(f"Order {order_id} already has this kind of action; '{action}' was not recorded.")
        self.order_id, self.action = order_id, action


def approval_limit() -> int:
    return policy_values.value("platform", "approval_limit_inr")


def money_out(s: Session, order_id: str) -> int:
    """Money already paid out or promised for an order (refunds done, approved or awaiting approval).
    Rejected requests don't count. Used so two actions can never return the same money twice."""
    with connect(s.db_path) as conn:
        row = conn.execute("SELECT COALESCE(SUM(amount), 0) AS out FROM actions WHERE order_id = ? "
                           "AND amount > 0 AND status != 'rejected'", (order_id,)).fetchone()
    return int(row["out"])


def needs_approval(amount: int) -> bool:
    """P2: money out above the limit is submitted for human approval, never completed by the agent."""
    return amount > approval_limit()


_INSERT = ("INSERT INTO actions (run_id, skill, customer_id, order_id, action, status, amount, resolves, "
           "reason, rule_ids, note, policy_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")


def record_action(s: Session, *, skill: str, action: str, reason: str, rule_ids: list[str],
                  order_id: str | None = None, amount: int = 0, note: str = "",
                  status: str = "done", resolves: bool = True,
                  conn: sqlite3.Connection | None = None) -> None:
    """The only writer of the actions table. Stamps the policy values version that decided the action.

    Pass `conn` to record the action in the caller's transaction (a tool that also changes the order:
    both happen or neither does). Raises DuplicateAction when the database's once-per-order indexes
    reject the insert; with `conn`, let it leave the caller's `with` block so the order change rolls back.
    """
    row = (s.run_id, skill, s.verified_customer_id, order_id, action, status, amount, int(resolves),
           reason, ",".join(rule_ids), note, policy_values.version())
    try:
        if conn is not None:
            conn.execute(_INSERT, row)
        else:
            with connect(s.db_path) as own:
                own.execute(_INSERT, row)
    except sqlite3.IntegrityError as e:
        if order_id is not None and "UNIQUE constraint failed: actions.order_id" in str(e):
            raise DuplicateAction(order_id, action) from e
        raise
