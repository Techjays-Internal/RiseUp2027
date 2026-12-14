"""What a model call costs: list prices in USD per million tokens.

The project reaches the model through the SubAPI gateway (a subscription), so the
marginal bill is zero; costs here are *notional* at list price, which is what the
same run would cost on a metered API key. Prices are per model (the gateway's
``claude`` means the current Sonnet) and can be overridden in .env.

Source: Anthropic's published model table (first-party API rates, as of 2026-11-03).
Until 2026-12-14 this file defaulted to $3/$15, which is Claude Sonnet 4.6's price, not
the current Sonnet's: every cost reported before then was 1.5x too high (DECISIONS.md).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Pricing:
    in_per_mtok: float = 2.0  # USD per million input tokens (Claude Sonnet 5.5)
    out_per_mtok: float = 10.0  # USD per million output tokens (Claude Sonnet 5.5)

    def cost(self, tokens_in: int | None, tokens_out: int | None) -> float:
        return ((tokens_in or 0) * self.in_per_mtok
                + (tokens_out or 0) * self.out_per_mtok) / 1_000_000


MODEL_PRICES = {
    "sonnet": Pricing(2.0, 10.0),   # Claude Sonnet 5.5
    "haiku": Pricing(0.10, 0.50),   # Claude Haiku 5.5 (prompts up to 100K tokens)
    "opus": Pricing(4.0, 20.0),     # Claude Opus 5.5
}


def pricing_for(model: str | None) -> Pricing | None:
    """List price for a gateway model name ("claude", "claude/haiku", "claude-opus-5-5"...).
    None when the price isn't known (e.g. "codex": not verified, never guessed)."""
    name = (model or "claude").casefold()
    for family, price in MODEL_PRICES.items():
        if family in name:
            return price
    if name in ("claude", "claude/default"):  # the gateway's default is the current Sonnet
        return MODEL_PRICES["sonnet"]
    return None
