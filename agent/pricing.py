"""List prices, for estimating what a run would cost on the paid API.

Nothing is billed: subAPI runs on the subscription and the scripted
model is free. The estimate is list price times gateway tokens; the
gateway reports no cache tokens, so only input and output prices count.
"""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Callable

log = logging.getLogger(__name__)

SOURCE_URL = "https://platform.claude.com/docs/en/about-claude/pricing"
CHECKED_ON = "2026-12-10"
# US dollars per million tokens: (input, output).
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
}
LIST_BASIS = "list price x gateway tokens"
ENV_BASIS = "env price x gateway tokens"
SCRIPTED_BASIS = "scripted stand-in, no tokens"


def env_number(
    var: str, parse: Callable[[str], float] = float, *, allow_zero: bool = True
) -> float | None:
    """A number from env; None when unset or unusable, with a warning.

    Prices and run limits (agent.guards) both read env through this.
    parse is int for a count, so "6.5" is unusable there.
    """
    text = os.environ.get(var)
    if text is None:
        return None
    try:
        value = parse(text)
        usable = math.isfinite(value) and (value > 0 or (allow_zero and value == 0))
    except (ValueError, OverflowError):  # a huge int overflows isfinite
        usable = False
    if not usable:
        kind = "non-negative" if allow_zero else "positive"
        log.warning("ignoring %s=%r: not a %s number", var, text, kind)
        return None
    return value


def estimate(model: str, input_tokens: int, output_tokens: int) -> tuple[float | None, str]:
    """Estimate one model call's cost in US dollars at list price.

    `AGENT_PRICE_INPUT_PER_MTOK` and `AGENT_PRICE_OUTPUT_PER_MTOK`
    replace the list prices, for any model, when set.

    Args:
        model: The model that served the call, with or without the
            "subapi/" prefix.
        input_tokens: Input tokens the gateway reported.
        output_tokens: Output tokens the gateway reported.

    Returns:
        The estimate in dollars, rounded to 6 decimals, or None when
        the model has no price; and its basis, in plain words.
    """
    if model == "scripted":  # ScriptedModel.name
        return 0.0, SCRIPTED_BASIS
    name = model.removeprefix("subapi/")
    listed_in, listed_out = PRICES.get(name, (None, None))
    env_in = env_number("AGENT_PRICE_INPUT_PER_MTOK")
    env_out = env_number("AGENT_PRICE_OUTPUT_PER_MTOK")
    price_in = listed_in if env_in is None else env_in
    price_out = listed_out if env_out is None else env_out
    if price_in is None or price_out is None:
        return None, f"no price for {name}; no estimate"
    usd = (input_tokens * price_in + output_tokens * price_out) / 1_000_000
    basis = LIST_BASIS if env_in is None and env_out is None else ENV_BASIS
    return round(usd, 6), basis
