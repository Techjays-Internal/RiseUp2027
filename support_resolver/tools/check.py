from support_resolver.policy.rules import AUTO_APPROVE_LIMIT, needs_approval, refund_eligibility
from support_resolver.tools.read import ORDER_ID
from support_resolver.tools.remedies import remedy_blocked_reason, replaced_value, replacement_problem
from support_resolver.tools.registry import NOT_FOUND, owned_order, refunded_so_far, tool


@tool(
    "check_refund_eligibility",
    "Check whether an order can be refunded under store policy, the most that can be refunded, "
    f"and whether a refund needs human approval (above ${AUTO_APPROVE_LIMIT:.2f}).",
    {"order_id": ORDER_ID},
    ["order_id"],
    returns=("order_id", "eligible", "reason", "needs_approval"),
)
def check_refund_eligibility(ctx, order_id: str) -> dict:
    o = owned_order(ctx, order_id)
    if o is None:
        return dict(NOT_FOUND)
    prior = refunded_so_far(ctx, o["id"])
    e = refund_eligibility(o, prior, ctx.today)
    blocked = remedy_blocked_reason(ctx, o["id"]) if e.eligible else None
    # Same rule as issue_refund: the limit covers everything refunded or replaced on the order.
    so_far = prior + replaced_value(ctx, o["id"])
    return {
        "order_id": o["id"],
        "eligible": e.eligible and not blocked,
        "reason": blocked or e.reason,
        "max_amount": e.max_amount,
        "needs_approval": e.eligible and not blocked and needs_approval(so_far + e.max_amount),
    }


@tool(
    "check_replacement_eligibility",
    "Check whether an order (or specific items) can be replaced under store policy, the replacement's value, "
    f"and whether it needs human approval (above ${AUTO_APPROVE_LIMIT:.2f}).",
    {
        "order_id": ORDER_ID,
        "item_ids": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Item ids to replace (from get_order). Omit for the whole order.",
        },
    },
    ["order_id"],
    returns=("order_id", "eligible", "reason", "needs_approval"),
)
def check_replacement_eligibility(ctx, order_id: str, item_ids: list[str] | None = None) -> dict:
    o = owned_order(ctx, order_id)
    if o is None:
        return dict(NOT_FOUND)
    value, _, problem = replacement_problem(ctx, o, item_ids)
    problem = remedy_blocked_reason(ctx, o["id"]) or problem
    return {
        "order_id": o["id"],
        "eligible": problem is None,
        "reason": problem or "Eligible for replacement.",
        "value": value,
        # Same rule as create_replacement: the limit covers everything refunded or replaced on the order.
        "needs_approval": problem is None
        and needs_approval(refunded_so_far(ctx, o["id"]) + replaced_value(ctx, o["id"]) + value),
    }
