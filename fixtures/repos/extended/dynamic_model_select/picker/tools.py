"""Price lookup tool and its OpenAI function schema."""

PRICES = {"sku-1": 9.99, "sku-2": 24.5}


def lookup_price(sku: str) -> dict:
    """Current price of a product."""
    return {"sku": sku, "price": PRICES.get(sku)}


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_price",
            "description": "Current price of a product by SKU",
            "parameters": {"type": "object", "properties": {"sku": {"type": "string"}}, "required": ["sku"]},
        },
    }
]
