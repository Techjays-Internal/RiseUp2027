"""Platform guards every skill uses: identity and ownership, one resolution per order, money limits,
and the single place that writes to the actions table. Rules in docs/policies/platform.md."""

from __future__ import annotations

from typing import Any

from ..store.database import connect
from .session import Session

APPROVAL_LIMIT = 5000  # P2: money out above this needs a human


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


def needs_approval(amount: int) -> bool:
    """P2: money out above the limit is submitted for human approval, never completed by the agent."""
    return amount > APPROVAL_LIMIT


def record_action(s: Session, *, skill: str, action: str, reason: str, rule_ids: list[str],
                  order_id: str | None = None, amount: int = 0, note: str = "",
                  status: str = "done", resolves: bool = True) -> None:
    """The only writer of the actions table."""
    with connect(s.db_path) as conn:
        conn.execute("INSERT INTO actions (run_id, skill, customer_id, order_id, action, status, amount, "
                     "resolves, reason, rule_ids, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (s.run_id, skill, s.verified_customer_id, order_id, action, status, amount,
                      int(resolves), reason, ",".join(rule_ids), note))
