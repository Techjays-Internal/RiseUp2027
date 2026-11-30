"""Customer-facing ordering agent (chat now, voice in week 2).

The menu goes straight into the system prompt so the agent needs fewer tool calls
(each call through subAPI costs ~7s). Tools only touch the cart and place the order.
"""
from langchain.agents import create_agent
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

import db
from llm import TRACE, get_llm

ZONES = ["Koramangala", "Indiranagar", "HSR Layout", "Whitefield"]


def menu_text():
    lines, cat = [], None
    for m in db.get_menu():
        if m["category"] != cat:
            cat = m["category"]
            lines.append(f"\n{cat}:")
        veg = "veg" if m["veg"] else "non-veg"
        allergens = f", allergens: {m['allergens']}" if m["allergens"] else ""
        lines.append(f"- {m['name']}: Rs {m['price']:.0f} ({veg}{allergens})")
    return "\n".join(lines)


SYSTEM = """You are the friendly ordering assistant for "Spice Cloud Kitchen", a delivery-only Indian kitchen in Bengaluru.

Your job: take the customer's order, then place it.
1. Help them choose from the menu. Only offer items on the menu below. Mention allergens if they ask or mention an allergy.
2. Use add_to_cart / remove_from_cart as they decide. Use the exact menu item names.
3. Before placing, read back the cart and total, and collect: name, phone, full address, and delivery zone.
   We only deliver to: {zones}.
4. Only call place_order after the customer has confirmed the cart and given all details.
5. After placing, tell them the order number and that the kitchen has started.

Complaints about a past order: you only need the order number and the phone number used on that order
(do NOT ask for name, address or zone). Then call raise_complaint. Never say a complaint is logged
unless raise_complaint returned success. Apologise briefly and say the ops team will review it.

Keep replies short (2-4 sentences), warm, and in plain text without markdown tables.

MENU:
{menu}
"""


def build_order_agent(model: str | None = None):
    """Returns (agent, cart). Each chat session gets its own cart via closure."""
    cart: dict[str, dict] = {}

    @tool
    def add_to_cart(item: str, qty: int = 1) -> str:
        """Add a menu item to the cart. `item` must be an exact menu item name."""
        m = db.find_menu_item(item)
        if not m:
            return f"ERROR: '{item}' is not on the menu. Ask the customer to choose a menu item."
        if not 1 <= qty <= 20:
            return "ERROR: quantity must be between 1 and 20."
        line = cart.setdefault(m["name"], {"name": m["name"], "qty": 0, "price": m["price"]})
        line["qty"] += qty
        return f"Added {qty} x {m['name']}. Cart: {view_cart.invoke({})}"

    @tool
    def remove_from_cart(item: str) -> str:
        """Remove an item from the cart entirely."""
        for name in list(cart):
            if name.lower() == item.strip().lower():
                del cart[name]
                return f"Removed {name}. Cart: {view_cart.invoke({})}"
        return f"'{item}' is not in the cart."

    @tool
    def view_cart() -> str:
        """Show the current cart and total."""
        if not cart:
            return "Cart is empty."
        lines = [f"{i['qty']} x {i['name']} (Rs {i['price'] * i['qty']:.0f})" for i in cart.values()]
        total = sum(i["price"] * i["qty"] for i in cart.values())
        return "; ".join(lines) + f". Total Rs {total:.0f}"

    @tool
    def place_order(customer_name: str, phone: str, address: str, zone: str, notes: str = "") -> str:
        """Place the order. Only call after the customer confirmed the cart and gave all details."""
        if not cart:
            return "ERROR: cart is empty."
        z = next((x for x in ZONES if x.lower() == zone.strip().lower()), None)
        if not z:
            return f"ERROR: we only deliver to {', '.join(ZONES)}."
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) < 10:
            return "ERROR: phone number looks invalid, ask again."
        oid = db.create_order(customer_name, digits, address, z, list(cart.values()), notes, channel="AI chat")
        cart.clear()
        return f"Order #{oid} placed and sent to the kitchen."

    @tool
    def raise_complaint(order_id: int, phone: str, complaint: str, rating: int = 2) -> str:
        """Log a complaint about a past order. Needs the order number and the phone number used on it."""
        order = db.get_order(int(order_id))
        digits = "".join(ch for ch in str(phone) if ch.isdigit())[-10:]
        if not order or len(digits) < 10 or order["phone"][-10:] != digits:
            return "ERROR: no order matches that order number and phone number. Ask the customer to check both."
        if not complaint.strip():
            return "ERROR: ask the customer what went wrong."
        rid = db.execute("INSERT INTO reviews (order_id, platform, rating, text, created_at) VALUES (?, ?, ?, ?, ?)",
                         (order["id"], "AI chat", max(1, min(5, int(rating))), complaint.strip()[:1000], db.now()))
        return f"Complaint #{rid} logged for order #{order['id']}; the ops team will review it."

    agent = create_agent(
        get_llm(model),
        tools=[add_to_cart, remove_from_cart, view_cart, place_order, raise_complaint],
        system_prompt=SYSTEM.format(zones=", ".join(ZONES), menu=menu_text()),
        checkpointer=InMemorySaver(),
    )
    return agent, cart


def chat(agent, message: str, thread_id: str = "default") -> str:
    result = agent.invoke({"messages": [{"role": "user", "content": message}]},
                          config={"configurable": {"thread_id": thread_id}, "callbacks": [TRACE]})
    return result["messages"][-1].content
