"""Order tools and their OpenAI function schemas."""

ORDERS = {
    "A100": {"status": "processing", "item": "headphones"},
    "A101": {"status": "shipped", "item": "keyboard"},
}


def lookup_order(order_id: str) -> dict:
    """Return the order record, or an error."""
    order = ORDERS.get(order_id)
    return dict(order) if order else {"error": "unknown order"}


def cancel_order(order_id: str) -> dict:
    """Cancel an order that has not shipped yet."""
    order = ORDERS.get(order_id)
    if order is None:
        return {"error": "unknown order"}
    if order["status"] == "shipped":
        return {"error": "already shipped"}
    order["status"] = "cancelled"
    return {"order_id": order_id, "status": "cancelled"}


def _schema(name: str, desc: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    }


TOOLS = [
    _schema("lookup_order", "Look up an order by id"),
    _schema("cancel_order", "Cancel an order that has not shipped"),
]
TOOL_FUNCS = {"lookup_order": lookup_order, "cancel_order": cancel_order}
