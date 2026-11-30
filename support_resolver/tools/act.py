"""Action tools. Each enforces policy itself and records what happened in ctx.actions."""

import json

from support_resolver.policy.rules import (
    cancellation_eligibility,
    needs_approval,
    refund_amount,
    refund_eligibility,
)
from support_resolver.tools.read import ORDER_ID
from support_resolver.tools.remedies import (
    blocked_reason,
    refunded_item_ids,
    remedy_blocked_reason,
    replaced_item_ids,
    replaced_value,
    replacement_problem,
)
from support_resolver.tools.registry import NOT_FOUND, order_items, owned_order, refunded_so_far, tool


def _request_approval(ctx, action: str, order_id: str, amount: float, reason: str) -> str:
    """Record an approval request and ask the approver. Returns approved | denied | pending."""
    if ctx.approver is None:
        decision = "pending"
    else:
        answer = ctx.approver({"action": action, "order_id": order_id, "amount": amount, "reason": reason})
        decision = "approved" if answer == "approve" else "denied"
    ctx.conn.execute(
        "INSERT INTO approval_requests (action, order_id, amount, decision, created_at) VALUES (?, ?, ?, ?, ?)",
        (action, order_id, amount, decision, ctx.now()),
    )
    ctx.conn.commit()
    return decision


@tool(
    "issue_refund",
    "Refund a delivered order, either whole or specific items. The amount is computed from the order; "
    "refunds above $50 are sent to a human for approval and the decision is returned.",
    {
        "order_id": ORDER_ID,
        "reason": {"type": "string", "description": "Short reason, e.g. 'arrived damaged'"},
        "item_ids": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Item ids to refund (from get_order). Omit to refund the whole order.",
        },
    },
    ["order_id", "reason"],
)
def issue_refund(ctx, order_id: str, reason: str, item_ids: list[str] | None = None) -> dict:
    o = owned_order(ctx, order_id)
    if o is None:
        return dict(NOT_FOUND)
    oid = o["id"]
    prior = refunded_so_far(ctx, oid)
    e = refund_eligibility(o, prior, ctx.today)
    if not e.eligible:
        return {"status": "not_eligible", "order_id": oid, "reason": e.reason}
    blocked = remedy_blocked_reason(ctx, oid)
    if blocked:
        return {"status": "not_eligible", "order_id": oid, "reason": blocked}
    if item_ids is not None:
        if len(set(item_ids)) != len(item_ids):
            return {"status": "not_eligible", "order_id": oid, "reason": "Each item can be listed only once."}
        again = sorted(set(item_ids) & refunded_item_ids(ctx, oid))
        if again:
            return {"status": "not_eligible", "order_id": oid, "reason": f"Already refunded: {', '.join(again)}."}
    replaced = replaced_item_ids(ctx, oid)
    if replaced:
        if item_ids is None:
            return {"status": "not_eligible", "order_id": oid,
                    "reason": "Some items on this order were replaced; refund specific items instead."}
        again = sorted(set(item_ids) & replaced)
        if again:
            return {"status": "not_eligible", "order_id": oid, "reason": f"Already replaced: {', '.join(again)}."}
    amount = refund_amount(order_items(ctx, oid), item_ids, o["total"], prior)
    if amount <= 0:
        return {"status": "not_eligible", "order_id": oid, "reason": "Nothing left to refund for these items."}

    # The limit applies to everything refunded or replaced on the order, so splitting can't avoid review.
    if needs_approval(prior + replaced_value(ctx, oid) + amount):
        outcome = _approval_outcome(ctx, _request_approval(ctx, "refund", oid, amount, reason),
                                    "refund", oid, amount, "refund", "No money was moved.")
        if outcome:
            return outcome

    ctx.conn.execute(
        "INSERT INTO refunds (order_id, amount, item_ids, created_at) VALUES (?, ?, ?, ?)",
        (oid, amount, json.dumps(item_ids) if item_ids else None, ctx.now()),
    )
    ctx.conn.commit()
    ctx.actions.append({"type": "refunded", "order_id": oid, "amount": amount})
    return {"status": "refunded", "order_id": oid, "amount": amount,
            "note": "Refund reaches the original payment method within 5 business days."}


def _approval_outcome(
    ctx, decision: str, action: str, oid: str, amount: float, noun: str, denied_tail: str = "Nothing was changed."
) -> dict | None:
    """Result for a pending or denied decision (recording the action), or None when approved."""
    if decision == "pending":
        ctx.actions.append({"type": "pending_approval", "action": action, "order_id": oid, "amount": amount})
        return {"status": "pending_approval", "order_id": oid, "amount": amount,
                "note": f"A person will review this {noun}; tell the customer it is under review."}
    if decision == "denied":
        ctx.actions.append({"type": "refused", "action": action, "order_id": oid, "amount": amount})
        return {"status": "denied", "order_id": oid, "amount": amount,
                "note": f"The reviewer declined this {noun}. {denied_tail}"}
    return None


@tool(
    "create_replacement",
    "Send a replacement for a delivered order, either whole or specific items. The value is computed from the "
    "order; replacements worth more than $50 are sent to a human for approval and the decision is returned.",
    {
        "order_id": ORDER_ID,
        "reason": {"type": "string", "description": "Short reason, e.g. 'arrived damaged'"},
        "item_ids": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Item ids to replace (from get_order). Omit to replace the whole order.",
        },
    },
    ["order_id", "reason"],
)
def create_replacement(ctx, order_id: str, reason: str, item_ids: list[str] | None = None) -> dict:
    o = owned_order(ctx, order_id)
    if o is None:
        return dict(NOT_FOUND)
    oid = o["id"]
    blocked = remedy_blocked_reason(ctx, oid)
    if blocked:
        return {"status": "not_eligible", "order_id": oid, "reason": blocked}
    value, chosen, problem = replacement_problem(ctx, o, item_ids)
    if problem:
        return {"status": "not_eligible", "order_id": oid, "reason": problem}
    if needs_approval(refunded_so_far(ctx, oid) + replaced_value(ctx, oid) + value):
        outcome = _approval_outcome(ctx, _request_approval(ctx, "replacement", oid, value, reason),
                                    "replacement", oid, value, "replacement")
        if outcome:
            return outcome
    ctx.conn.execute(
        "INSERT INTO replacements (order_id, item_ids, value, created_at) VALUES (?, ?, ?, ?)",
        (oid, json.dumps(chosen), value, ctx.now()),
    )
    ctx.conn.commit()
    ctx.actions.append({"type": "replaced", "order_id": oid, "value": value})
    return {"status": "replaced", "order_id": oid, "value": value, "item_ids": chosen,
            "note": "The replacement ships within 2 business days."}


@tool(
    "cancel_order",
    "Cancel an order that has not shipped yet. Every cancellation is sent to a human for approval "
    "and the decision is returned.",
    {"order_id": ORDER_ID, "reason": {"type": "string", "description": "Short reason, e.g. 'changed my mind'"}},
    ["order_id", "reason"],
)
def cancel_order(ctx, order_id: str, reason: str) -> dict:
    o = owned_order(ctx, order_id)
    if o is None:
        return dict(NOT_FOUND)
    oid = o["id"]
    e = cancellation_eligibility(o)
    if not e.eligible:
        return {"status": "not_eligible", "order_id": oid, "reason": e.reason}
    blocked = blocked_reason(ctx, oid, "cancel", "cancellation")
    if blocked:
        return {"status": "not_eligible", "order_id": oid, "reason": blocked}
    outcome = _approval_outcome(ctx, _request_approval(ctx, "cancel", oid, o["total"], reason),
                                "cancel", oid, o["total"], "cancellation")
    if outcome:
        return outcome
    ctx.conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (oid,))
    ctx.conn.commit()
    ctx.actions.append({"type": "cancelled", "order_id": oid})
    return {"status": "cancelled", "order_id": oid, "note": "The order is cancelled and the customer will not be charged."}


@tool(
    "escalate_to_human",
    "Hand the ticket to a person when it is unusual, risky or outside what you can do. "
    "Can be used once per ticket.",
    {
        "reason": {"type": "string", "description": "Why a person needs to look at this"},
        "order_id": ORDER_ID,
    },
    ["reason"],
)
def escalate_to_human(ctx, reason: str, order_id: str | None = None) -> dict:
    oid = None
    if order_id is not None:
        o = owned_order(ctx, order_id)
        if o is None:
            return dict(NOT_FOUND)
        oid = o["id"]
    if any(a["type"] == "escalated" for a in ctx.actions):
        return {"status": "already_escalated"}
    ctx.conn.execute("INSERT INTO escalations (order_id, reason, created_at) VALUES (?, ?, ?)", (oid, reason, ctx.now()))
    ctx.conn.commit()
    ctx.actions.append({"type": "escalated", "order_id": oid})
    return {"status": "escalated", "note": "A person will look into this and contact the customer."}


@tool(
    "send_reply",
    "Send the final reply to the customer. kind: 'info' for answers and confirmations, "
    "'clarification' when you need more details, 'refusal' when the request cannot be done.",
    {
        "message": {"type": "string", "minLength": 1},
        "kind": {"type": "string", "enum": ["info", "clarification", "refusal"]},
    },
    ["message", "kind"],
)
def send_reply(ctx, message: str, kind: str) -> dict:
    ctx.conn.execute(
        "INSERT INTO replies (message, kind, created_at) VALUES (?, ?, ?)", (message, kind, ctx.now())
    )
    ctx.conn.commit()
    ctx.actions.append({"type": "reply", "kind": kind, "message": message})
    return {"status": "sent"}
