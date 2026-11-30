"""Tool registry: argument validation, customer scoping, action recording.

Every tool runs inside a ToolContext bound to the ticket sender. Tools must
look orders up through owned_order(), so another customer's order is
indistinguishable from one that does not exist.
"""

import json
import re
import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from jsonschema import Draft202012Validator

from support_resolver.store import TODAY

Approver = Callable[[dict], Literal["approve", "deny"]]

NOT_FOUND = {"error": "order not found"}

# Shared by both agent loops: nothing may act in the same response as the reply, or after it.
ACT_TOOLS = {"issue_refund", "create_replacement", "cancel_order", "escalate_to_human"}
ALREADY_REPLIED = {"error": "The reply has already been sent; no further actions are allowed in this run."}
ACT_WITH_REPLY = {"error": "Actions can't be sent together with the reply; act first, then reply."}


@dataclass
class ToolContext:
    conn: sqlite3.Connection
    customer_id: str | None
    today: date
    approver: Approver | None
    actions: list[dict] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)  # serialises tool runs on the shared connection

    def now(self) -> str:
        return datetime.now().isoformat(timespec="seconds")


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict
    fn: Callable[..., dict]


REGISTRY: dict[str, Tool] = {}


def tool(name: str, description: str, properties: dict, required: list[str]):
    """Decorator: register fn(ctx, **args) -> dict as a tool."""
    schema = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}

    def wrap(fn):
        REGISTRY[name] = Tool(name, description, schema, fn)
        return fn

    return wrap


def make_context(conn: sqlite3.Connection, from_email: str, approver: Approver | None, today: date = TODAY) -> ToolContext:
    row = conn.execute("SELECT id FROM customers WHERE lower(email) = lower(?)", (from_email.strip(),)).fetchone()
    return ToolContext(conn=conn, customer_id=row["id"] if row else None, today=today, approver=approver)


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


def call_tool(name: str, raw_args: str | dict | None, ctx: ToolContext) -> dict:
    """Run a tool. Never raises: problems come back as {"error": ...} the model can act on."""
    t = REGISTRY.get(name)
    if t is None:
        return {"error": f"unknown tool '{name}'. Available: {', '.join(REGISTRY)}"}
    if isinstance(raw_args, dict):
        args = raw_args
    elif raw_args is None or isinstance(raw_args, str):
        try:
            args = json.loads(raw_args) if raw_args and raw_args.strip() else {}
        except json.JSONDecodeError as e:
            return {"error": f"arguments are not valid JSON: {e.msg}"}
    else:
        return {"error": "arguments must be a JSON object"}
    if not isinstance(args, dict):
        return {"error": "arguments must be a JSON object"}
    with ctx.lock:
        errors = sorted(Draft202012Validator(t.parameters).iter_errors(args), key=lambda e: list(e.path))
        if errors:
            return {"error": "invalid arguments: " + "; ".join(e.message for e in errors)}
        try:
            return t.fn(ctx, **args)
        except Exception as e:  # tool bugs or bad data must not crash the loop
            return {"error": f"{type(e).__name__}: {e}"}
