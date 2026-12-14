"""Mock store adapter.

This file plays the role of a client's e-commerce backend (catalog, cart, orders,
policies). In a real deployment you replace it with an adapter that calls the
store's own APIs; the MCP server and the agents stay the same.

There is one demo shopper. The cart, orders and stock are saved to MEMORY_DIR/store.json after every change
(Week 2: the shopper's cart and orders must survive a restart, like they would in a real store).
"""

import json
import math
import os
import re
from datetime import date, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "products.json"
PRODUCTS: dict[str, dict] = {p["id"]: p for p in json.loads(DATA.read_text())}

ORDER_STEPS = ["Placed", "Packed", "Shipped", "Out for delivery", "Delivered"]

POLICY = {
    "returns": (
        "Most items can be returned within 30 days of delivery if unused and in original packaging. "
        "Fashion items: 15 days. Opened video games and software cannot be returned unless faulty. "
        "Grocery items cannot be returned; contact support if something arrives damaged. "
        "Refunds go back to the original payment method within 5-7 business days after pickup."
    ),
    "shipping": (
        "Standard delivery takes 3-5 business days; free on orders over $35, otherwise $4.99. "
        "You get a tracking update at every step."
    ),
    "payment": "We accept cash on delivery, card, and mobile wallets. This demo only supports cash on delivery.",
}
RETURN_DAYS = {"Fashion": 15}
NON_RETURNABLE = {"Gaming": "Opened games/software are not returnable unless faulty.",
                  "Grocery": "Food items are not returnable; contact support if damaged."}

_cart: dict[str, int] = {}  # product_id -> quantity
_orders: dict[str, dict] = {}
_next_order = 1001


def _norm(word: str) -> str:
    """Very light stemming so 'headsets' matches 'headset'."""
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _tokens(text: str) -> list[str]:
    return [_norm(w) for w in re.findall(r"[a-z0-9]+", text.lower())]


# Search index, built once: product id -> (title words, other words).
_INDEX: dict[str, tuple[set[str], set[str]]] = {
    pid: (set(_tokens(p["title"])),
          set(_tokens(" ".join(p["features"]) + " " + p.get("description", "") + " " + p["category"] + " " + p["brand"])))
    for pid, p in PRODUCTS.items()
}


def _brief(p: dict) -> dict:
    return {k: p[k] for k in ("id", "title", "category", "brand", "price", "rating", "rating_count", "image", "stock")}


# ---------- catalog ----------

def categories() -> list[str]:
    return sorted({p["category"] for p in PRODUCTS.values()})


def _popularity(p: dict) -> float:
    return (p["rating"] or 0) * math.log10(10 + (p["rating_count"] or 0))


def trending(limit: int = 24) -> list[dict]:
    """Most popular in-stock products, at most 2 per category so the mix stays varied."""
    picked, per_cat = [], {}
    for p in sorted(PRODUCTS.values(), key=_popularity, reverse=True):
        if p["stock"] > 0 and per_cat.get(p["category"], 0) < 2:
            per_cat[p["category"]] = per_cat.get(p["category"], 0) + 1
            picked.append(_brief(p))
        if len(picked) == limit:
            break
    return picked


def top_in(category: str, limit: int = 3) -> list[dict]:
    items = [p for p in PRODUCTS.values() if p["category"] == category and p["stock"] > 0]
    return [_brief(p) for p in sorted(items, key=_popularity, reverse=True)[:limit]]


def search(query: str = "", category: str | None = None, min_price: float | None = None,
           max_price: float | None = None, limit: int = 6) -> list[dict]:
    """Simple keyword search with filters. Out-of-stock items are skipped.

    The last query word is the kind of product ("mechanical keyboard", "kids headphones"). If any match has it in the
    title, matches without it are dropped: car-seat straps "for kids" are not headphones (Week 3, change 2)."""
    words = [w for w in _tokens(query) if len(w) > 1]
    scored = []
    for p in PRODUCTS.values():
        if p["stock"] <= 0:
            continue
        if category and category.lower() not in p["category"].lower():
            continue
        if min_price is not None and p["price"] < min_price:
            continue
        if max_price is not None and p["price"] > max_price:
            continue
        title, rest = _INDEX[p["id"]]
        score = sum(3 * (w in title) + (w in rest) for w in words) if words else 1
        if score > 0:
            # Ties: prefer well-rated products that many people rated.
            scored.append((score, _popularity(p), p))
    if words and (same_kind := [s for s in scored if words[-1] in _INDEX[s[2]["id"]][0]]):
        scored = same_kind
    scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
    return [_brief(p) for _, _, p in scored[:limit]]


def product(product_id: str) -> dict | None:
    return PRODUCTS.get(product_id)


# ---------- cart ----------

def _state_file() -> Path:
    return Path(os.getenv("MEMORY_DIR", str(DATA.parent.parent / "memory"))) / "store.json"


def _save() -> None:
    try:
        path = _state_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        stock = {pid: p["stock"] for pid, p in PRODUCTS.items()}
        path.write_text(json.dumps({"cart": _cart, "orders": _orders, "next_order": _next_order, "stock": stock}))
    except OSError:
        pass  # the demo keeps working in memory


def _load() -> bool:
    global _next_order
    try:
        state = json.loads(_state_file().read_text())
    except (OSError, ValueError):
        return False
    _cart.clear()
    _cart.update(state["cart"])
    _orders.clear()
    _orders.update(state["orders"])
    _next_order = state["next_order"]
    for pid, stock in state["stock"].items():
        if pid in PRODUCTS:
            PRODUCTS[pid]["stock"] = stock
    return True


def cart() -> dict:
    items = []
    for pid, qty in _cart.items():
        p = PRODUCTS[pid]
        items.append({**_brief(p), "quantity": qty, "line_total": round(p["price"] * qty, 2)})
    subtotal = round(sum(i["line_total"] for i in items), 2)
    shipping = 0.0 if subtotal >= 35 or subtotal == 0 else 4.99
    return {"items": items, "subtotal": subtotal, "shipping": shipping, "total": round(subtotal + shipping, 2)}


def add_to_cart(product_id: str, quantity: int = 1) -> dict:
    if not isinstance(quantity, int) or quantity < 1:
        raise ValueError(f"Quantity must be a whole number of at least 1 (got {quantity}).")
    p = PRODUCTS.get(product_id)
    if not p:
        raise ValueError(f"No product with id {product_id}")
    if p["stock"] < _cart.get(product_id, 0) + quantity:
        raise ValueError(f"Only {p['stock']} left of {p['title']}")
    _cart[product_id] = _cart.get(product_id, 0) + quantity
    _save()
    return cart()


def remove_from_cart(product_id: str) -> dict:
    if product_id not in _cart:
        inside = ", ".join(f"{pid} ({PRODUCTS[pid]['title'][:40]})" for pid in _cart) or "nothing (the cart is empty)"
        raise ValueError(f"{product_id} is not in the cart. The cart has: {inside}.")
    _cart.pop(product_id)
    _save()
    return cart()


# ---------- orders ----------

def _new_order(items: list[dict], total: float, placed: date, step: int) -> dict:
    global _next_order
    oid = f"ORD-{_next_order}"
    _next_order += 1
    order = {
        "id": oid,
        "placed_on": placed.isoformat(),
        "items": items,
        "total": total,
        "payment": "Cash on delivery",
        "status": ORDER_STEPS[step],
        "step": step,
        "steps": ORDER_STEPS,
        "estimated_delivery": (placed + timedelta(days=4)).isoformat(),
        "delivered_on": (placed + timedelta(days=4)).isoformat() if step == 4 else None,
    }
    _orders[oid] = order
    return order


def checkout() -> dict:
    c = cart()
    if not c["items"]:
        raise ValueError("Your cart is empty")
    for i in c["items"]:
        PRODUCTS[i["id"]]["stock"] -= i["quantity"]
    _cart.clear()
    order = _new_order(c["items"], c["total"], date.today(), 0)
    _save()
    return order


def orders() -> list[dict]:
    return sorted(_orders.values(), key=lambda o: o["placed_on"], reverse=True)


def order(order_id: str) -> dict | None:
    return _orders.get(order_id.strip().upper())


def return_eligibility(order_id: str) -> dict:
    o = order(order_id)
    if not o:
        raise ValueError(f"No order with id {order_id}")
    if not o["delivered_on"]:
        return {"order_id": o["id"], "eligible": False, "reason": f"Order is not delivered yet (status: {o['status']})."}
    delivered = date.fromisoformat(o["delivered_on"])
    results = []
    for item in o["items"]:
        if item["category"] in NON_RETURNABLE:
            results.append({"product": item["title"], "eligible": False, "reason": NON_RETURNABLE[item["category"]]})
            continue
        days = RETURN_DAYS.get(item["category"], 30)
        last_day = delivered + timedelta(days=days)
        ok = date.today() <= last_day
        results.append({"product": item["title"], "eligible": ok, "return_by": last_day.isoformat(),
                        "reason": f"{days}-day return window " + ("is open." if ok else "has closed.")})
    return {"order_id": o["id"], "delivered_on": o["delivered_on"], "items": results}


def _seed() -> None:
    """A few past orders for the demo shopper, so order tracking and returns have data."""
    def line(pid: str, qty: int = 1) -> dict:
        p = PRODUCTS[pid]
        return {**_brief(p), "quantity": qty, "line_total": round(p["price"] * qty, 2)}
    def pick(category: str, n: int = 0) -> str:
        return [p["id"] for p in PRODUCTS.values() if p["category"] == category][n]
    today = date.today()
    picks = [[pick("Electronics", 2), pick("Fashion", 3)], [pick("Gaming", 4)], [pick("Home & Kitchen", 1), pick("Books", 0)]]
    for items_ids, days_ago, step in [(picks[0], 10, 4), (picks[1], 2, 2), (picks[2], 0, 1)]:
        items = [line(pid) for pid in items_ids]
        _new_order(items, round(sum(i["line_total"] for i in items), 2), today - timedelta(days=days_ago), step)


def reset() -> None:
    """Back to the starting state: catalog stock, empty cart, the 3 seeded orders (used by evals)."""
    global _next_order
    PRODUCTS.clear()
    PRODUCTS.update({p["id"]: p for p in json.loads(DATA.read_text())})
    _cart.clear()
    _orders.clear()
    _next_order = 1001
    _seed()
    _save()


_seed()
_load()
