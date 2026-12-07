"""List prices in USD per million tokens (input, output). Used to put a dollar
figure on traces; SubAPI itself bills the subscription, not per token."""

# Anthropic list prices, checked 2026-12-08. SubAPI's aliases run the Claude Code CLI,
# which resolves them to the current models: Sonnet 5.5, Haiku 5.5 and Opus 5.5.
# (Until 2026-12-08 the aliases carried the older Sonnet 4.6-era prices, $3/$15,
# so costs recorded before then are 1.5x the current list price.)
PRICES: dict[str, tuple[float, float]] = {
    "claude": (2.00, 10.00),
    "claude/sonnet": (2.00, 10.00),
    "claude/haiku": (0.10, 0.50),
    "claude/opus": (4.00, 20.00),
    # Direct API model IDs, for the no-SubAPI fallback.
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}


def cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return (prompt_tokens * price[0] + completion_tokens * price[1]) / 1_000_000
