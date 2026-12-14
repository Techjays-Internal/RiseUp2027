"""Tool registry: argument validation, customer scoping, action recording.

Every tool runs inside a ToolContext bound to the ticket sender. Tools must
look orders up through owned_order(), so another customer's order is
indistinguishable from one that does not exist.
"""

import json
import re
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Literal

from jsonschema import Draft202012Validator
from langgraph.errors import GraphBubbleUp

from support_resolver.store import TODAY

Approver = Callable[[dict], Literal["approve", "deny"]]

NOT_FOUND = {"error": "order not found on this customer's account. Ask the customer to check the order number, "
                      "or call list_orders."}

# Shared by both agent loops: nothing may act in the same response as the reply, or after it.
ACT_TOOLS = {"issue_refund", "create_replacement", "cancel_order", "escalate_to_human"}
LOOP_EXEMPT = {"send_reply"}  # already ends the run
ALREADY_REPLIED = {"error": "The reply has already been sent; no further actions are allowed in this run."}
LOOKUP_TIMEOUT = {"error": "The lookup took too long and was stopped. Try again once; if it fails again, escalate to a member of our team."}
ACT_TIMEOUT = {"error": "The action took too long and was stopped. It may or may not have gone through, "
                        "so do not retry it: escalate to a member of our team."}
TRY_ELSE = " Try a different approach or escalate to a member of our team."
ACT_WITH_REPLY = {"error": "Actions can't be sent together with the reply; act first, then reply."}


@dataclass
class ToolContext:
    conn: sqlite3.Connection
    customer_id: str | None
    today: date
    approver: Approver | None
    actions: list[dict] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)  # serialises tool runs on the shared connection
    call_counts: dict[str, int] = field(default_factory=dict)  # identical-call counts, for loop detection
    loop_detected: bool = False
    tool_timeout_s: float = 10.0
    # When True, gated act tools pause the graph with interrupt() instead of asking ctx.approver.
    pause_for_approval: bool = False
    # Approval rows being resumed: the remedy block checks skip them so a resumed tool doesn't block itself.
    resuming_approval_ids: set[int] = field(default_factory=set)
    # Set once a refusal sent before any other tool call has been bounced (see send_reply).
    blind_refusal_bounced: bool = False
    # Tools withheld from this run (weakened-agent evals): called by name, they look like unknown tools.
    disabled_tools: frozenset[str] = frozenset()

    def now(self) -> str:
        return datetime.now(UTC).replace(tzinfo=None).isoformat(timespec="seconds")  # UTC, no offset


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    fn: Callable[..., dict]
    returns: tuple[str, ...] = ()  # fields every non-error result must have; checked by call_tool


REGISTRY: dict[str, Tool] = {}


def tool(name: str, description: str, properties: dict, required: list[str], *, returns: tuple[str, ...]):
    """Decorator: register fn(ctx, **args) -> dict as a tool. `returns` names the fields every result
    must carry unless it is an {"error": ...} result."""
    schema = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}

    def wrap(fn):
        REGISTRY[name] = Tool(name, description, schema, fn, tuple(returns))
        return fn

    return wrap


def make_context(conn: sqlite3.Connection, from_email: str, approver: Approver | None, today: date = TODAY,
                 *, tool_timeout_s: float = 10.0, disabled_tools: tuple[str, ...] = ()) -> ToolContext:
    row = conn.execute("SELECT id FROM customers WHERE lower(email) = lower(?)", (from_email.strip(),)).fetchone()
    return ToolContext(conn=conn, customer_id=row["id"] if row else None, today=today, approver=approver,
                       tool_timeout_s=tool_timeout_s, disabled_tools=frozenset(disabled_tools))


def normalize_order_id(s: str) -> str:
    m = re.search(r"\d+", s)
    return f"O-{m.group(0)}" if m else s.strip().upper()


def owned_order(ctx: ToolContext, order_id: str) -> sqlite3.Row | None:
    if ctx.customer_id is None:
        return None
    return ctx.conn.execute(
        "SELECT * FROM orders WHERE id = ? AND customer_id = ?", (normalize_order_id(order_id), ctx.customer_id)
    ).fetchone()


def order_items(ctx: ToolContext, order_id: str) -> list[dict]:
    rows = ctx.conn.execute("SELECT id, sku, name, price, qty FROM order_items WHERE order_id = ? ORDER BY id", (order_id,))
    return [dict(r) for r in rows]


def refunded_so_far(ctx: ToolContext, order_id: str) -> float:
    total = ctx.conn.execute("SELECT COALESCE(SUM(amount), 0) FROM refunds WHERE order_id = ?", (order_id,)).fetchone()[0]
    return round(total, 2)


def openai_tools(names: list[str] | None = None) -> list[dict]:
    selected = [REGISTRY[n] for n in names] if names else list(REGISTRY.values())
    return [
        {"type": "function", "function": {"name": t.name, "description": t.description, "parameters": t.parameters}}
        for t in selected
    ]


def repeat_error(name: str) -> dict:
    return {"error": f"You already called {name} with these arguments and got the same result. "
                     "Choose a different action or reply to the customer."}


def _call_key(name: str, args: dict) -> str:
    keyed = dict(args)
    if isinstance(keyed.get("order_id"), str):
        keyed["order_id"] = normalize_order_id(keyed["order_id"])
    return name + json.dumps(keyed, sort_keys=True, default=str)


def _rollback(ctx: ToolContext) -> None:
    """Drop any half-done write so a later commit cannot persist it."""
    try:
        ctx.conn.rollback()
    except Exception:
        pass


def result_problem(t: Tool, result: object) -> str | None:
    """Why a tool's return value can't go back to the model, or None if it can."""
    if not isinstance(result, dict):
        return f"returned {type(result).__name__} instead of an object"
    if "error" in result:
        return None if isinstance(result["error"], str) else "returned an 'error' that is not text"
    missing = [f for f in t.returns if f not in result]
    if missing:
        return "returned a result missing " + ", ".join(missing)
    try:
        json.dumps(result)
    except (TypeError, ValueError) as e:
        return f"returned a result that is not JSON ({e})"
    return None


def _bad_result_error(name: str, problem: str) -> dict:
    if name in ACT_TOOLS:  # a write may already have committed, so retrying could act twice
        return {"error": f"Internal error: {name} {problem}. The action may or may not have gone through, "
                         "so do not retry it: escalate to a member of our team."}
    return {"error": f"Internal error: {name} {problem}.{TRY_ELSE}"}


def call_tool(name: str, raw_args: str | dict | None, ctx: ToolContext) -> dict:
    """Run a tool. Never raises: problems come back as {"error": ...} the model can act on.

    The tool's return value is checked too (see result_problem): it must be a JSON-serialisable dict
    with the tool's declared `returns` fields, or an {"error": "<text>"} dict. Anything else is a tool
    bug and becomes an error result, worded like a failure of that tool.

    The one exception is LangGraph's GraphBubbleUp (GraphInterrupt from interrupt() in a gated act
    tool): it is re-raised after rolling back any uncommitted write, so the graph can pause. It is
    not a failure and is not turned into an error dict.
    """
    t = REGISTRY.get(name)
    if t is None or name in ctx.disabled_tools:
        return {"error": f"unknown tool '{name}'. Call one of: "
                         f"{', '.join(n for n in REGISTRY if n not in ctx.disabled_tools)}"}
    if isinstance(raw_args, dict):
        args = raw_args
    elif raw_args is None or isinstance(raw_args, str):
        try:
            args = json.loads(raw_args) if raw_args and raw_args.strip() else {}
        except json.JSONDecodeError as e:
            return {"error": f"arguments are not valid JSON: {e.msg}. Resend the call with a valid JSON object."}
    else:
        return {"error": "arguments must be a JSON object. Resend the call with named arguments."}
    if not isinstance(args, dict):
        return {"error": "arguments must be a JSON object. Resend the call with named arguments."}
    with ctx.lock:
        errors = sorted(Draft202012Validator(t.parameters).iter_errors(args), key=lambda e: list(e.path))
        if errors:
            return {"error": "invalid arguments: " + "; ".join(e.message for e in errors) + ". Fix them and call again."}
        if name not in LOOP_EXEMPT:
            key = _call_key(name, args)
            count = ctx.call_counts.get(key, 0) + 1
            ctx.call_counts[key] = count
            if count >= 3:  # the third identical call is refused, the fourth ends the run
                ctx.loop_detected = ctx.loop_detected or count >= 4
                return repeat_error(name)
        deadline = time.monotonic() + ctx.tool_timeout_s
        # SQLite calls this every 1000 VM steps; nonzero aborts the running query with "interrupted".
        ctx.conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 1000)
        try:
            result = t.fn(ctx, **args)
        except sqlite3.OperationalError as e:
            _rollback(ctx)
            if "interrupted" in str(e) or getattr(e, "sqlite_errorcode", None) == sqlite3.SQLITE_INTERRUPT:
                return dict(ACT_TIMEOUT if name in ACT_TOOLS else LOOKUP_TIMEOUT)
            return {"error": f"{type(e).__name__}: {e}{TRY_ELSE}"}
        except GraphBubbleUp:  # interrupt(): the graph pauses here and re-runs the tool on resume
            _rollback(ctx)
            raise
        except Exception as e:  # tool bugs or bad data must not crash the loop
            _rollback(ctx)
            return {"error": f"{type(e).__name__}: {e}{TRY_ELSE}"}
        finally:
            ctx.conn.set_progress_handler(None, 0)
        problem = result_problem(t, result)
        if problem:  # a tool bug: never hand the model (or the trace) something it can't use
            _rollback(ctx)
            return _bad_result_error(name, problem)
        return result
