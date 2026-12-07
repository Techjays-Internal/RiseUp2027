"""Simulation commerce: mimics the Swiggy Instamart flow with mock data. Never purchases anything."""

import asyncio
import random
import time

from .. import db
from ..core.catalog import FixtureCatalog
from ..core.planner import plan_for_order
from .base import CommerceError

ADDRESS = {"id": "sim-home", "label": "Home (simulated)", "line": "221B Demo Street, Indiranagar, Bengaluru"}
TOOLS = [
    "get_addresses", "search_products", "update_cart", "get_cart", "clear_cart",
    "get_payment_options", "checkout", "get_orders", "track_order",
]
TRACK_STAGES = [(15, "Order confirmed"), (30, "Packing your order"), (50, "Out for delivery"), (None, "Delivered")]


class MockCommerce:
    name = "simulation"

    def __init__(self) -> None:
        self.cart_items: list[dict] = []
        self.active_orders: dict[str, float] = {}  # order_id -> placed timestamp

    async def status(self) -> dict:
        return {
            "mode": "simulation",
            "authenticated": True,
            "connected": True,
            "server": "mock-instamart (no real purchases)",
            "tools": [{"name": t, "description": "simulated"} for t in TOOLS],
            "last_error": None,
        }

    async def list_addresses(self) -> dict:
        return {"addresses": [ADDRESS], "default_id": ADDRESS["id"], "needs_choice": False}

    def _cart(self) -> dict:
        subtotal = sum(i["unit_price"] * i["quantity"] for i in self.cart_items)
        delivery = 0 if subtotal >= 199 or not self.cart_items else 30
        handling = 4 if self.cart_items else 0
        total = subtotal + delivery + handling
        return {
            "items": [
                {"name": f"{i['name']} ({i['size']})", "quantity": i["quantity"], "price": i["unit_price"] * i["quantity"]}
                for i in self.cart_items
            ],
            "bill_lines": [
                {"label": "Item total", "value": f"₹{subtotal:g}"},
                {"label": "Delivery fee", "value": f"₹{delivery:g}"},
                {"label": "Handling fee", "value": f"₹{handling:g}"},
            ],
            "total": float(total),
            "total_display": f"₹{total:g}",
        }

    async def prepare_cart(self, lines: list[dict], settings: dict) -> dict:
        await asyncio.sleep(0.3)  # feel like a network round-trip
        # Same restock agent as live mode, searching the offline catalogue (unknown items get a simulated product).
        catalog = FixtureCatalog.load(synthesize_missing=True)
        out, _, agent_info = await plan_for_order(lines, catalog, settings, log=lambda *a: db.add_log(*a))
        self.cart_items = [
            {"name": l["product"]["name"], "size": l["product"]["size"], "unit_price": l["product"]["unit_price"] or 0,
             "quantity": l["packs"]}
            for l in out if l["status"] == "ok"
        ]
        if not self.cart_items:
            raise CommerceError("None of the needed items are available: " + "; ".join(l["note"] for l in out))
        return {
            "address": ADDRESS,
            "lines": out,
            "cart": self._cart(),
            "payment_methods": [
                {"id": "cash", "label": "Cash on Delivery", "group": "Cash", "supported": True, "note": ""},
                {"id": "swiggypay", "label": "Swiggy Money", "group": "SwiggyPay", "supported": True, "note": ""},
                {"id": "gpay", "label": "Google Pay (UPI)", "group": "UPI", "supported": False,
                 "note": "UPI needs the in-app payment step; not supported in this POC"},
            ],
            "agent": agent_info,
        }

    async def get_cart(self) -> dict:
        return self._cart()

    async def clear_cart(self) -> None:
        self.cart_items = []

    async def active_order_ids(self) -> list[str]:
        return list(self.active_orders)

    async def checkout(self, address_id: str, payment_group: str, confirm_duplicate: bool, settings: dict) -> dict:
        await asyncio.sleep(1.2)
        if not self.cart_items:
            raise CommerceError("Cart is empty")
        outcome = settings.get("mock_checkout_outcome", "success")
        if outcome == "duplicate" and not confirm_duplicate:
            return {
                "outcome": "duplicate",
                "order_id": None,
                "message": "Probable duplicate: a similar order was placed recently. Re-checkout with "
                "confirmDuplicate only if the user confirms they want it anyway.",
            }
        if outcome == "rejected":
            return {"outcome": "ambiguous", "order_id": None,
                    "message": "Simulated rejection: Cash on Delivery is not available for this order."}
        order_id = f"SIM-{random.randint(100000, 999999)}"
        if outcome == "ambiguous":
            # The order goes through but the response is lost - reconciliation should find it.
            self.active_orders[order_id] = time.time()
            self.cart_items = []
            return {"outcome": "ambiguous", "order_id": None, "message": "Simulated network timeout after checkout was sent"}
        self.active_orders[order_id] = time.time()
        self.cart_items = []
        return {"outcome": "success", "order_id": order_id, "message": "Order placed (simulated)"}

    async def track(self, order: dict) -> dict:
        oid = order["data"].get("swiggy_order_id")
        placed = self.active_orders.get(oid) or time.time()
        elapsed = time.time() - placed
        status = next(label for limit, label in TRACK_STAGES if limit is None or elapsed < limit)
        delivered = status == "Delivered"
        if delivered:
            self.active_orders.pop(oid, None)
        eta = max(0, 50 - int(elapsed))
        return {"status_text": status, "delivered": delivered,
                "details": "Delivered (simulated)" if delivered else f"Simulated ETA ~{eta}s"}
