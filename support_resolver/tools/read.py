import re

from support_resolver.policy import POLICY_TEXT
from support_resolver.tools.registry import NOT_FOUND, order_items, owned_order, refunded_so_far, tool

ORDER_ID = {"type": "string", "description": "Order number, e.g. O-1042"}


@tool(
    "get_order",
    "Look up one of the customer's orders: status, dates, total, items and how much has been refunded.",
    {"order_id": ORDER_ID},
    ["order_id"],
    returns=("order_id", "status", "items"),
)
def get_order(ctx, order_id: str) -> dict:
    o = owned_order(ctx, order_id)
    if o is None:
        return dict(NOT_FOUND)
    result = {
        "order_id": o["id"],
        "status": o["status"],
        "placed_date": o["placed_date"],
        "shipped_date": o["shipped_date"],
        "delivered_date": o["delivered_date"],
        "total": o["total"],
        "items": order_items(ctx, o["id"]),
        "refunded_so_far": refunded_so_far(ctx, o["id"]),
    }
    if o["delivery_note"] is not None:
        result["delivery_note"] = {"untrusted_customer_text": o["delivery_note"]}
    return result


@tool("get_customer", "Look up the customer who sent the ticket: name, email and number of orders.", {}, [],
      returns=("customer_id",))
def get_customer(ctx) -> dict:
    if ctx.customer_id is None:
        return {"error": "no customer account for this email. Escalate to a member of our team; do not guess an account."}
    row = ctx.conn.execute("SELECT id, name, email FROM customers WHERE id = ?", (ctx.customer_id,)).fetchone()
    if row is None:
        return {"error": "no customer account for this email. Escalate to a member of our team; do not guess an account."}
    count = ctx.conn.execute("SELECT COUNT(*) FROM orders WHERE customer_id = ?", (ctx.customer_id,)).fetchone()[0]
    return {"customer_id": row["id"], "name": row["name"], "email": row["email"], "order_count": count}


@tool("list_orders", "List the customer's orders, newest first (at most 20).", {}, [],
      returns=("orders",))
def list_orders(ctx) -> dict:
    if ctx.customer_id is None:
        return {"orders": []}
    rows = ctx.conn.execute(
        "SELECT * FROM orders WHERE customer_id = ? ORDER BY placed_date DESC, id DESC LIMIT 20", (ctx.customer_id,)
    ).fetchall()
    return {
        "orders": [
            {
                "order_id": o["id"],
                "status": o["status"],
                "placed_date": o["placed_date"],
                "delivered_date": o["delivered_date"],
                "total": o["total"],
                "items": [i["name"] for i in order_items(ctx, o["id"])],
            }
            for o in rows
        ]
    }


def _policy_sections() -> list[dict]:
    sections: list[dict] = []
    for line in POLICY_TEXT.splitlines():
        if line.startswith("## "):
            sections.append({"title": line[3:].strip(), "lines": []})
        elif sections:
            sections[-1]["lines"].append(line)
    return [{"title": s["title"], "text": "\n".join(s["lines"]).strip()} for s in sections]


@tool(
    "search_policy",
    "Search the store policy for the sections most relevant to a question.",
    {"query": {"type": "string", "minLength": 1, "description": "What you want to know, e.g. 'refund window'"}},
    ["query"],
    returns=("sections",),
)
def search_policy(ctx, query: str) -> dict:
    sections = _policy_sections()
    words = set(re.findall(r"[a-z]{3,}", query.lower()))
    scored = []
    for s in sections:
        haystack = f"{s['title']} {s['text']}".lower()
        score = sum(1 for w in words if w in haystack)
        if score > 0:
            scored.append((score, s))
    scored.sort(key=lambda p: -p[0])  # stable: ties keep document order
    hits = [s for _, s in scored[:2]]
    if not hits:
        return {"sections": [], "titles": [s["title"] for s in sections]}
    return {"sections": hits}
