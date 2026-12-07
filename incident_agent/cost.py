"""What a model call costs in US dollars, from the tokens it used.

cost = input_tokens x input price + output_tokens x output price   (prices per 1M tokens)

Example: Gemini 4 Hydrogen, 10,000 tokens in and 1,000 out:
    10,000 x $1.50 / 1M + 1,000 x $7.50 / 1M = $0.015 + $0.0075 = $0.0225

- Gemini is billed per token, so this is real money.
- SubAPI runs on the Claude subscription and bills nothing per call. Its cost is
  what the same tokens would cost on the paid Claude API (``billed: False``), so
  the two backends can be compared and we know what production would pay.
- ``PRICE_INPUT_PER_MTOK`` and ``PRICE_OUTPUT_PER_MTOK`` in ``.env`` replace the
  table, e.g. when a price changes or for a model that isn't listed.
- A model with no price gets cost ``None`` (unknown), never 0.
"""
import os
from dataclasses import asdict, dataclass
from typing import Optional

# USD per 1M tokens: (input, output). Standard paid tier, no caching or batch discount.
# Checked 2026-12-08 (see DECISIONS.md); re-check before relying on the numbers.
PRICES = {
    'gemini-4-hydrogen': (1.50, 7.50),
    # SubAPI's 'claude' runs Claude Code's default Sonnet (SUBAPI_CLAUDE_MODEL=sonnet); Sonnet 5.5 list price
    'claude': (2.00, 10.00),
    'claude/sonnet': (2.00, 10.00),
    'claude-sonnet-5-5': (2.00, 10.00),
}

BILLED_BACKENDS = ('gemini',)


@dataclass(frozen=True)
class Price:
    input_per_mtok: Optional[float]
    output_per_mtok: Optional[float]
    source: str        # 'table', 'env' or 'unknown'
    billed: bool       # True: real money; False: what the paid API would charge (SubAPI subscription)

    @property
    def known(self) -> bool:
        return self.input_per_mtok is not None and self.output_per_mtok is not None

    def cost(self, input_tokens: Optional[int], output_tokens: Optional[int]) -> Optional[float]:
        """Dollars for one call, or None if the price or the usage is unknown."""
        if not self.known or input_tokens is None or output_tokens is None:
            return None
        return (input_tokens * self.input_per_mtok + output_tokens * self.output_per_mtok) / 1_000_000

    def as_dict(self) -> dict:
        return asdict(self)


def price_for(backend: str, model: str, env=None) -> Price:
    env = os.environ if env is None else env
    billed = backend in BILLED_BACKENDS
    if env.get('PRICE_INPUT_PER_MTOK') and env.get('PRICE_OUTPUT_PER_MTOK'):
        return Price(float(env['PRICE_INPUT_PER_MTOK']), float(env['PRICE_OUTPUT_PER_MTOK']), 'env', billed)
    if model in PRICES:
        return Price(*PRICES[model], 'table', billed)
    return Price(None, None, 'unknown', billed)
