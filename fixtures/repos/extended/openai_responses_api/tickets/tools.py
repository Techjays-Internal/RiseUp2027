"""Customer tier lookup and its Responses API function-tool schema."""

TIERS = {"c-1": "enterprise", "c-2": "free"}

TIER_TOOL = {
    "type": "function",
    "name": "get_customer_tier",
    "description": "Support tier of a customer",
    "parameters": {
        "type": "object",
        "properties": {"customer_id": {"type": "string"}},
        "required": ["customer_id"],
        "additionalProperties": False,
    },
    "strict": True,
}


def get_customer_tier(customer_id: str) -> str:
    return TIERS.get(customer_id, "unknown")
