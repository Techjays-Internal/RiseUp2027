"""List prices in USD per million tokens (input, output). Used to put a dollar
figure on traces; SubAPI itself bills the subscription, not per token."""

PRICES: dict[str, tuple[float, float]] = {
    "claude": (3.00, 15.00),
    "claude/sonnet": (3.00, 15.00),
    "claude/haiku": (1.00, 5.00),
    "claude/opus": (5.00, 25.00),
}


def cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return (prompt_tokens * price[0] + completion_tokens * price[1]) / 1_000_000
