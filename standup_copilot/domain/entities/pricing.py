"""What a model call costs: list prices in USD per million tokens.

The project reaches the model through the SubAPI gateway (a subscription), so the
marginal bill is zero; costs here are *notional* at list price, which is what the
same run would cost on a metered API key. Prices are configurable (.env)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Pricing:
    in_per_mtok: float = 3.0  # USD per million input tokens
    out_per_mtok: float = 15.0  # USD per million output tokens

    def cost(self, tokens_in: int | None, tokens_out: int | None) -> float:
        return ((tokens_in or 0) * self.in_per_mtok
                + (tokens_out or 0) * self.out_per_mtok) / 1_000_000
