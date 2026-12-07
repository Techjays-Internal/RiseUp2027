"""What a model call costs, in US dollars, from published paid-tier prices.

    cost_usd("gemini-3.5-flash-lite", {"prompt": 900, "output": 12})   # text tokens
    live_cost_usd("gemini-4-live", audio_in_s=60, audio_out_s=20, video_s=0)

Prices are per million tokens (text) and per minute (live audio and video), as Google publishes
them. A model that is not in the table is never guessed: its cost is None, and a run with one
unpriced call has an unknown total. The offline planner is not a model and costs nothing.

Sources, checked 8 Dec 2026:
- gemini-4-live: Google AI Studio pricing page, paid tier. Text $0.75 in / $4.50 out (output
  includes thinking); audio $3.00 in / $12.00 out per 1M tokens, or $0.005 / $0.018 per minute;
  image and video $1.00 per 1M, or $0.002 per minute.
- gemini-3.5-flash-lite: the same page, Standard tab, paid tier. $0.30 in (text, image, video or
  audio) / $2.50 out per 1M tokens, output including thinking.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    text_in: float  # USD per 1M input tokens
    text_out: float  # USD per 1M output tokens (thinking included)
    audio_in_min: float | None = None  # USD per minute of audio sent to a live model
    audio_out_min: float | None = None  # USD per minute of audio it speaks
    video_min: float | None = None  # USD per minute of camera video sent to it


PRICES: dict[str, Price] = {
    "gemini-4-live": Price(0.75, 4.50, audio_in_min=0.005, audio_out_min=0.018, video_min=0.002),
    "gemini-3.5-flash-lite": Price(0.30, 2.50),
}
FREE = ("offline-planner",)


def cost_usd(model: str, tokens: dict | None) -> float | None:
    """Text tokens ({"prompt", "output"}) at the model's rates; None when unknown."""
    if model in FREE:
        return 0.0
    price = PRICES.get(model)
    if price is None or tokens is None:
        return None
    prompt = tokens.get("prompt") or 0
    output = tokens.get("output") or 0
    return (prompt * price.text_in + output * price.text_out) / 1_000_000


def live_cost_usd(
    model: str,
    *,
    audio_in_s: float,
    audio_out_s: float,
    video_s: float,
    text_in_tokens: int = 0,
    text_out_tokens: int = 0,
) -> float | None:
    """A live session's cost from its minutes of audio and video plus its text tokens."""
    price = PRICES.get(model)
    if price is None or price.audio_in_min is None:
        return None
    minutes = (
        audio_in_s * price.audio_in_min
        + audio_out_s * (price.audio_out_min or 0)
        + video_s * (price.video_min or 0)
    ) / 60
    text = (text_in_tokens * price.text_in + text_out_tokens * price.text_out) / 1_000_000
    return minutes + text
