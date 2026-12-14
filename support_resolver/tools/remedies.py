"""Helpers shared by the replacement and refund tools and their eligibility checks."""

import json

from support_resolver.policy.rules import replacement_eligibility, replacement_value
from support_resolver.tools.registry import order_items


def refunded_item_ids(ctx, order_id: str) -> set[str]:
    ids: set[str] = set()
    for row in ctx.conn.execute("SELECT item_ids FROM refunds WHERE order_id = ? AND item_ids IS NOT NULL", (order_id,)):
        ids.update(json.loads(row["item_ids"]))
    return ids


def replaced_item_ids(ctx, order_id: str) -> set[str]:
    ids: set[str] = set()
    for row in ctx.conn.execute("SELECT item_ids FROM replacements WHERE order_id = ?", (order_id,)):
        ids.update(json.loads(row["item_ids"]))
    return ids


def replaced_value(ctx, order_id: str) -> float:
    total = ctx.conn.execute("SELECT COALESCE(SUM(value), 0) FROM replacements WHERE order_id = ?", (order_id,)).fetchone()[0]
    return round(total, 2)


def replacement_problem(ctx, order, item_ids: list[str] | None) -> tuple[float, list[str], str | None]:
    """Apply the replacement rules. Returns (value, item ids, reason); reason is set when not allowed."""
    e = replacement_eligibility(order, ctx.today)
    if not e.eligible:
        return 0.0, [], e.reason
    oid = order["id"]
    items = order_items(ctx, oid)
    if item_ids is not None:
        if not item_ids:
            return 0.0, [], "Name at least one item to replace, or omit item_ids to replace the whole order."
        if len(set(item_ids)) != len(item_ids):
            return 0.0, [], "Each item can be listed only once."
    try:
        value = replacement_value(items, item_ids)
    except ValueError as err:
        return 0.0, [], str(err)
    chosen = list(item_ids) if item_ids is not None else [i["id"] for i in items]
    whole_refund = ctx.conn.execute(
        "SELECT 1 FROM refunds WHERE order_id = ? AND item_ids IS NULL", (oid,)
    ).fetchone()
    if whole_refund:
        return 0.0, [], "This order has already been refunded, so it cannot also be replaced."
    taken = sorted(set(chosen) & (refunded_item_ids(ctx, oid) | replaced_item_ids(ctx, oid)))
    if taken:
        return 0.0, [], f"Already refunded or replaced: {', '.join(taken)}."
    return value, chosen, None


def _not_resuming(ctx) -> tuple[str, tuple]:
    """SQL fragment and params that skip the approval rows being resumed (see ToolContext)."""
    ids = tuple(sorted(ctx.resuming_approval_ids))
    if not ids:
        return "", ()
    return f" AND id NOT IN ({', '.join('?' * len(ids))})", ids


def blocked_reason(ctx, oid: str, action: str, noun: str) -> str | None:
    skip, skip_ids = _not_resuming(ctx)
    blocked = ctx.conn.execute(
        "SELECT decision FROM approval_requests WHERE order_id = ? AND action = ? AND decision IN ('pending', 'denied')"
        + skip,
        (oid, action, *skip_ids),
    ).fetchone()
    if not blocked:
        return None
    why = "is already waiting for review by our team" if blocked["decision"] == "pending" else "was declined by our team"
    return f"A {noun} for this order {why}."


def remedy_blocked_reason(ctx, oid: str) -> str | None:
    """A pending or denied review of a refund or a replacement blocks both, so one cannot dodge the other."""
    skip, skip_ids = _not_resuming(ctx)
    blocked = ctx.conn.execute(
        "SELECT decision FROM approval_requests WHERE order_id = ? AND action IN ('refund', 'replacement') "
        "AND decision IN ('pending', 'denied')" + skip + " ORDER BY id LIMIT 1",
        (oid, *skip_ids),
    ).fetchone()
    if not blocked:
        return None
    if blocked["decision"] == "pending":
        return "A refund or replacement for this order is waiting for review by our team."
    return ("A refund or replacement for this order was declined by our team, so no further refund or "
            "replacement is possible on this order; offer escalation instead.")
