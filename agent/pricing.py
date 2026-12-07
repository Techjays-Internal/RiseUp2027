"""
pricing.py: turns token counts into an estimated cost in US dollars (Week 2, cost awareness).

WHY "ESTIMATED"
    We reach Claude through subAPI on a Claude Team login, so these runs cost nothing extra.
    In production the same agent would call the paid API, so we price every step at the
    public API list price to know what each question WOULD cost. That number drives the
    Week 2 cost cap and the before/after comparisons.

PRICES (US$ per 1 million tokens, Anthropic API list price, checked 2026-12-07)
    Input tokens  = everything sent to Claude (instructions + conversation + tool results).
    Output tokens = what Claude writes back (tool calls + answer). Output is 5x dearer.
    subAPI's model names map to the current models of each family:
        "claude" / "claude/sonnet" -> Sonnet 5.5,  "claude/haiku" -> Haiku 5.5,  "claude/opus" -> Opus 5.5
    Assumption: subAPI runs the current model of each family. If prices change, edit PRICES only.

USE
    cost_usd("claude", input_tokens=2500, output_tokens=300)   # -> 0.008
"""

PRICES = {                      # model name -> (input $ per 1M tokens, output $ per 1M tokens)
    "sonnet": (2.00, 10.00),
    "haiku": (0.10, 0.50),
    "opus": (4.00, 20.00),
}
DEFAULT_FAMILY = "sonnet"       # plain "claude" in subAPI means Sonnet
USD_TO_INR = 88.0               # rough rate, only for showing rupees next to dollars


def family(model: str | None) -> str:
    """'claude/haiku' -> 'haiku'; anything unknown (e.g. 'claude') -> 'sonnet'."""
    name = (model or "").lower()
    return next((f for f in PRICES if f in name), DEFAULT_FAMILY)


def cost_usd(model: str | None, input_tokens: int | None, output_tokens: int | None) -> float:
    """Estimated cost of one model call, in US dollars (rounded to 1/10,000 of a cent)."""
    price_in, price_out = PRICES[family(model)]
    return round(((input_tokens or 0) * price_in + (output_tokens or 0) * price_out) / 1_000_000, 6)


if __name__ == "__main__":      # quick check: python agent/pricing.py
    for m in ("claude", "claude/haiku", "claude/opus"):
        print(f"{m:14} 20k in + 1k out = ${cost_usd(m, 20_000, 1_000):.4f}")
