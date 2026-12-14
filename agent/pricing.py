"""API-equivalent cost of a run. SubAPI goes through a Claude subscription, so nothing is billed per token;
these are the Anthropic API list prices the same tokens would cost (source: Claude API model table,
cached 2026-11-03). Update the table when prices change."""
from __future__ import annotations

# USD per 1M tokens: (input, output). Keys are CRA_MODEL values (SubAPI aliases → current generation).
PRICES: dict[str, tuple[float, float]] = {
    "claude": (2.00, 10.00),         # SubAPI default = sonnet → Claude Sonnet 5.5
    "claude/sonnet": (2.00, 10.00),
    "claude/haiku": (0.10, 0.50),    # Claude Haiku 5.5 (prompts up to 100K tokens)
    "claude/opus": (4.00, 20.00),    # Claude Opus 5.5
}


def cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return round((prompt_tokens * price[0] + completion_tokens * price[1]) / 1_000_000, 6)
