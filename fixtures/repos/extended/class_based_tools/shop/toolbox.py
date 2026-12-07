"""Shop tools as methods on one class."""

CATALOG = {"sku-1": {"name": "Trail shoes", "price": 89.0}, "sku-2": {"name": "Rain jacket", "price": 120.0}}


def _fn(name: str, desc: str, props: dict) -> dict:
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": list(props)}}}


class Toolbox:
    SCHEMAS = [
        _fn("search_products", "Search the catalog", {"query": {"type": "string"}}),
        _fn("add_to_cart", "Add a product to the cart", {"sku": {"type": "string"}, "qty": {"type": "integer"}}),
    ]

    def __init__(self) -> None:
        self.cart: dict[str, int] = {}

    def search_products(self, query: str) -> list[dict]:
        return [{"sku": s, **p} for s, p in CATALOG.items() if query.lower() in p["name"].lower()]

    def add_to_cart(self, sku: str, qty: int = 1) -> dict:
        if sku not in CATALOG:
            return {"error": f"unknown sku {sku}"}
        self.cart[sku] = self.cart.get(sku, 0) + qty
        return {"cart": dict(self.cart)}

    def registry(self) -> dict:
        return {"search_products": self.search_products, "add_to_cart": self.add_to_cart}
