"""Shared commerce types and helpers used by the simulation and live Swiggy back-ends.

Normalised shapes (both back-ends return these):

CartPreview = {
  "address": {"id", "label", "line"},
  "product": {"name", "size", "spin_id", "sku_id", "unit_price", "image_url", "max_quantity"},
  "quantity": int,
  "cart": Cart,
  "payment_methods": [{"id", "label", "group", "supported", "note"}],
}
Cart = {"items": [{"name", "quantity", "price"}], "bill_lines": [{"label", "value"}],
        "total": float | None, "total_display": str}
CheckoutResult = {"outcome": "success" | "duplicate" | "ambiguous", "order_id", "message"}
Tracking = {"status_text", "delivered": bool, "details"}
"""

import re


class CommerceError(Exception):
    """A definitive failure: nothing was placed, safe to show and let the user decide."""


class NotAuthenticated(CommerceError):
    pass


class CartNotEmpty(CommerceError):
    pass


class AddressNeeded(CommerceError):
    """The user must pick a delivery address before the agent can build a cart."""


def money(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    cleaned = re.sub(r"[^\d.]", "", str(value))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def norm_size(text: str) -> str:
    """'750 ml' / '750ML' / '0.75 l' -> comparable form."""
    t = str(text).lower().replace(" ", "")
    t = t.replace("ltr", "l").replace("litre", "l").replace("liter", "l")
    m = re.fullmatch(r"([\d.]+)(ml|l)", t)
    if m:
        qty = float(m.group(1)) * (1000 if m.group(2) == "l" else 1)
        return f"{qty:g}ml"
    return t


def cart_signature(cart: dict) -> tuple:
    items = tuple(sorted((str(i.get("name")), i.get("quantity")) for i in cart.get("items", [])))
    return items, cart.get("total")
