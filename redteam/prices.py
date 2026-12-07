"""What a run would cost at list prices, in US dollars.

Prices are per million tokens (input, output), Anthropic first-party API rates as of
November 2026. Runs through the local gateway are on a subscription and local models are
free, so for those the figure is an API-equivalent estimate, not a bill.
Override with RT_PRICE_IN and RT_PRICE_OUT (dollars per million tokens).
"""

import os

PER_MILLION = {
    "opus": (4.00, 20.00),      # Claude Opus 5.5
    "sonnet": (2.00, 10.00),    # Claude Sonnet 5.5
    "haiku": (0.10, 0.50),      # Claude Haiku 5.5
}
FREE = (0.0, 0.0)               # local models and the mock provider


def price_for(model: str) -> tuple[float, float]:
    if os.environ.get("RT_PRICE_IN") or os.environ.get("RT_PRICE_OUT"):
        return float(os.environ.get("RT_PRICE_IN", 0)), float(os.environ.get("RT_PRICE_OUT", 0))
    name = (model or "").lower()
    for key, price in PER_MILLION.items():
        if key in name:
            return price
    return FREE


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = price_for(model)
    return round(((input_tokens or 0) * price_in + (output_tokens or 0) * price_out) / 1_000_000, 6)
