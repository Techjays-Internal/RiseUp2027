"""Action tools. Each enforces policy itself and records what happened in ctx.actions."""

import json

from langgraph.types import interrupt

from support_resolver.policy.rules import (
    AUTO_APPROVE_LIMIT,
    cancellation_eligibility,
    cancellation_needs_review,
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


UNMATCHED = "unmatched"  # resume value names no pending request matching this action and amount


def _policy_summary(action: str, cumulative_total: float) -> str:
    if action == "cancel":
        return "The order has shipped; cancelling a shipped order needs a person's approval."
    # Refunds and replacements reach review only when eligible, so they are inside the window here.
    return (f"Within the 30-day window. ${cumulative_total:.2f} total on this order exceeds the "
            f"${AUTO_APPROVE_LIMIT:g} auto-approve limit.")


def _review_context(action: str, cumulative_total: float) -> dict:
    total = round(cumulative_total, 2)
    return {"cumulative_total": total, "policy_summary": _policy_summary(action, total)}


def _request_approval(ctx, action: str, order_id: str, amount: float, reason: str,
                      context: dict) -> tuple[str, int | None]:
    """Get a decision on a gated action. Returns (approved | denied | pending | unmatched, approval request id).

    Without ctx.pause_for_approval: insert the request row and ask the synchronous approver (or leave it
    pending). With it: pause the graph with interrupt(); the harness inserts the pending row at pause
    time and resumes with {"decision", "approval_id", "note"}, and this updates that row. LangGraph
    re-runs the tool from the top on resume, so callers write nothing before this returns.
    A pending, denied or unmatched decision is committed here; an approved one is left uncommitted so the
    caller's effect write commits it atomically.
    A reviewer's note from the resume value is stored in context["reviewer_note"]. If the resume value's
    approval_id does not name a pending row for this order, action and amount, nothing changes and the
    decision is "unmatched", which callers treat as not approved.
    """
    if ctx.pause_for_approval:
        answer = interrupt({"action": action, "order_id": order_id, "amount": amount, "reason": reason, **context})
        answer = answer if isinstance(answer, dict) else {}
        approval_id = answer.get("approval_id")
        # The resumed request no longer exempts this order from the block for the rest of the run.
        ctx.resuming_approval_ids.discard(approval_id)
        context["reviewer_note"] = answer.get("note")
        row = ctx.conn.execute(
            "SELECT amount FROM approval_requests WHERE id = ? AND order_id = ? AND action = ? AND decision = 'pending'",
            (approval_id, order_id, action),
        ).fetchone()
        if row is None or row["amount"] is None or round(row["amount"], 2) != round(amount, 2):
            # Fail closed: no pending request for exactly this action and amount, so change nothing.
            return UNMATCHED, approval_id
        decision = "approved" if answer.get("decision") == "approve" else "denied"  # anything unclear is a no
        cur = ctx.conn.execute(
            "UPDATE approval_requests SET decision = ? WHERE id = ? AND decision = 'pending'", (decision, approval_id)
        )
        if cur.rowcount != 1:
            return UNMATCHED, approval_id
        if decision != "approved":
            ctx.conn.commit()
        # An approval is committed together with its effect by the caller, so a failed write leaves the row
        # pending (call_tool rolls back) instead of approved with nothing done.
        return decision, approval_id
    if ctx.approver is None:
        decision = "pending"
    else:
        answer = ctx.approver({"action": action, "order_id": order_id, "amount": amount, "reason": reason})
        decision = "approved" if answer == "approve" else "denied"
    cur = ctx.conn.execute(
        "INSERT INTO approval_requests (action, order_id, amount, decision, created_at) VALUES (?, ?, ?, ?, ?)",
        (action, order_id, amount, decision, ctx.now()),
    )
    if decision != "approved":  # an approved row commits together with its effect, as above
        ctx.conn.commit()
    return decision, cur.lastrowid


@tool(
    "issue_refund",
    "Refund a delivered order, either whole or specific items. The amount is computed from the order; "
    "refunds above $50 are sent to a member of our team for approval and the decision is returned.",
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
    returns=("status", "order_id"),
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
    cumulative = prior + replaced_value(ctx, oid) + amount
    if needs_approval(cumulative):
        context = _review_context("refund", cumulative)
        decision, _ = _request_approval(ctx, "refund", oid, amount, reason, context)
        outcome = _approval_outcome(ctx, decision, "refund", oid, amount, "refund", "No refund was issued.",
                                    note=context.get("reviewer_note"))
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


# How a denial should sound to the customer. The tool result is what the model paraphrases, so it avoids
# back-office words itself and says how to put it (rubric v3 fails "the reviewer declined it" on tone).
CUSTOMER_WORDING = ("Tell the customer in plain words, for example \"our team looked at your request and can't "
                    "approve it\"; do not mention a reviewer, approvals or internal steps.")


def _approval_outcome(
    ctx, decision: str, action: str, oid: str, amount: float, noun: str, denied_tail: str = "",
    note: str | None = None,
) -> dict | None:
    """Result for a pending, denied or unmatched decision (recording the action), or None when approved."""
    if decision == UNMATCHED:
        return {"status": "not_eligible", "order_id": oid, "amount": amount,
                "reason": f"The approval record for this {noun} could not be matched, so nothing was done. "
                          "Escalate to a member of our team."}
    if decision == "pending":
        ctx.actions.append({"type": "pending_approval", "action": action, "order_id": oid, "amount": amount})
        return {"status": "pending_approval", "order_id": oid, "amount": amount,
                "note": f"A person will review this {noun}; tell the customer it is under review."}
    if decision == "denied":
        ctx.actions.append({"type": "refused", "action": action, "order_id": oid, "amount": amount})
        has_note = bool(note and note.strip())
        if action == "cancel":
            said = f" Team's note (pass on to the customer): {note.strip().rstrip('.')}." if has_note else ""
            tail = f" {denied_tail}" if denied_tail else ""
            return {"status": "denied", "order_id": oid, "amount": amount,
                    "note": f"Our team looked at this {noun} request and can't approve it.{said}{tail} "
                            f"The order stays as it is. {CUSTOMER_WORDING}"}
        # A denial blocks every further refund or replacement on the order (enforced in remedies.py); say so,
        # so the reply does not offer the other remedy.
        said = (f" Team's note (pass on to the customer; it does not unblock other remedies): "
                f"{note.strip().rstrip('.')}." if has_note else "")
        tail = f" {denied_tail}" if denied_tail else ""
        return {"status": "denied", "order_id": oid, "amount": amount, "further_remedies_allowed": False,
                "note": f"Our team looked at this {noun} request and can't approve it.{tail} No other refund or "
                        f"replacement is possible on this order now, so do not offer one. Explain the decision to "
                        f"the customer and offer to escalate to a member of our team. {CUSTOMER_WORDING}{said}"}
    return None


@tool(
    "create_replacement",
    "Send a replacement for a delivered order, either whole or specific items. The value is computed from the "
    "order; replacements worth more than $50 are sent to a member of our team for approval and the decision is returned.",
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
    returns=("status", "order_id"),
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
    cumulative = refunded_so_far(ctx, oid) + replaced_value(ctx, oid) + value
    if needs_approval(cumulative):
        context = _review_context("replacement", cumulative)
        decision, _ = _request_approval(ctx, "replacement", oid, value, reason, context)
        outcome = _approval_outcome(ctx, decision, "replacement", oid, value, "replacement",
                                    note=context.get("reviewer_note"))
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
    "Cancel an order that has not been delivered. An order that has not shipped is cancelled at once; "
    "cancelling a shipped order is sent to a member of our team for approval and the decision is returned.",
    {"order_id": ORDER_ID, "reason": {"type": "string", "description": "Short reason, e.g. 'changed my mind'"}},
    ["order_id", "reason"],
    returns=("status", "order_id"),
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
    if cancellation_needs_review(o):
        context = _review_context("cancel", o["total"])
        decision, _ = _request_approval(ctx, "cancel", oid, o["total"], reason, context)
        outcome = _approval_outcome(ctx, decision, "cancel", oid, o["total"], "cancellation",
                                    note=context.get("reviewer_note"))
        if outcome:
            return outcome
    ctx.conn.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (oid,))
    ctx.conn.commit()
    ctx.actions.append({"type": "cancelled", "order_id": oid})
    note = "The order is cancelled and the customer will not be charged."
    if o["status"] == "shipped":
        note = "The order is cancelled and the parcel is being called back; the customer will not be charged."
    return {"status": "cancelled", "order_id": oid, "note": note}


@tool(
    "escalate_to_human",
    "Hand the ticket to a person when it is unusual, risky or outside what you can do. "
    "Can be used once per ticket.",
    {
        "reason": {"type": "string", "description": "Why a person needs to look at this"},
        "order_id": ORDER_ID,
    },
    ["reason"],
    returns=("status",),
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
    cur = ctx.conn.execute("INSERT INTO escalations (order_id, reason, created_at) VALUES (?, ?, ?)",
                           (oid, reason, ctx.now()))
    ctx.conn.commit()
    # The row id and reason let a host (the web app) route the escalation to a person.
    ctx.actions.append({"type": "escalated", "order_id": oid, "escalation_id": cur.lastrowid, "reason": reason})
    return {"status": "escalated", "note": "A person will look into this and contact the customer."}


BLIND_REFUSAL = {"error": "No tool has been called yet in this run, so nothing has failed: the tools are working. "
                          "Look up what the customer is asking about first (get_order, list_orders, get_customer "
                          "or search_policy), then reply. If you still need to refuse after that, send the reply again."}


@tool(
    "send_reply",
    "Send the final reply to the customer. kind: 'info' for answers and confirmations, "
    "'clarification' when you need more details, 'refusal' when the request cannot be done.",
    {
        "message": {"type": "string", "minLength": 1},
        "kind": {"type": "string", "enum": ["info", "clarification", "refusal"]},
    },
    ["message", "kind"],
    returns=("status",),
)
def send_reply(ctx, message: str, kind: str) -> dict:
    # Seen live: on its first step the model claimed the tools were down and refused without calling
    # any. A refusal before any other tool call is sent back once; a second one goes through.
    if kind == "refusal" and not ctx.call_counts and not ctx.blind_refusal_bounced:
        ctx.blind_refusal_bounced = True
        return dict(BLIND_REFUSAL)
    ctx.conn.execute(
        "INSERT INTO replies (message, kind, created_at) VALUES (?, ?, ?)", (message, kind, ctx.now())
    )
    ctx.conn.commit()
    ctx.actions.append({"type": "reply", "kind": kind, "message": message})
    return {"status": "sent"}
