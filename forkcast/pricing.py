"""What a model call costs, in US dollars, from published paid-tier prices.

    cost_usd("gemini-3.5-flash-lite", {"prompt": 900, "output": 12})   # text tokens
    live_cost_usd("gemini-4-live", audio_in_s=60, audio_out_s=20, video_s=0)

Prices are per million tokens (text) and per minute (live audio and video), as Google publishes
them. A model that is not in the table is never guessed: its cost is None, and a run with one
unpriced call has an unknown total. The offline planner is not a model and costs nothing.

Sources, checked 8 Dec 2026 and again on 14 Dec 2026 (https://ai.google.dev/gemini-api/docs/pricing,
which now redirects to https://aistudio.google.com/docs/pricing; Standard tab, paid tier):
- gemini-4-live: Google AI Studio pricing page, paid tier. Text $0.75 in / $4.50 out (output
  includes thinking); audio $3.00 in / $12.00 out per 1M tokens, or $0.005 / $0.018 per minute;
  image and video $1.00 per 1M, or $0.002 per minute.
- gemini-3.5-flash-lite: the same page, Standard tab, paid tier. $0.30 in (text, image, video or
  audio) / $2.50 out per 1M tokens, output including thinking.
- gemini-3.8-flash and gemini-3.6-flash (Week 3's swap and judge models): $0.75 in / $3.75 out
  through 31 Dec 2026, then $1.50 / $7.50 from 1 Jan 2027 (PRICE_CHANGES).
- gemini-3.1-flash-lite: $0.25 in (text, image, video) / $1.50 out.
- gemini-2.5-flash-lite (Week 3's weakened agent): $0.10 in (text, image, video) / $0.40 out.
"""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Price:
    text_in: float  # USD per 1M input tokens
    text_out: float  # USD per 1M output tokens (thinking included)
    audio_in_min: float | None = None  # USD per minute of audio sent to a live model
    audio_out_min: float | None = None  # USD per minute of audio it speaks
    video_min: float | None = None  # USD per minute of camera video sent to it
    audio_in: float | None = None  # USD per 1M audio tokens sent to a live model
    video_in: float | None = None  # USD per 1M image or video tokens sent to it
    audio_out: float | None = None  # USD per 1M audio tokens it speaks


PRICES: dict[str, Price] = {
    "gemini-4-live": Price(
        0.75,
        4.50,
        audio_in_min=0.005,
        audio_out_min=0.018,
        video_min=0.002,
        audio_in=3.00,
        video_in=1.00,
        audio_out=12.00,
    ),
    "gemini-3.5-flash-lite": Price(0.30, 2.50),
    "gemini-3.8-flash": Price(0.75, 3.75),
    "gemini-3.6-flash": Price(0.75, 3.75),
    "gemini-3.1-flash-lite": Price(0.25, 1.50),
    "gemini-2.5-flash-lite": Price(0.10, 0.40),
}
# Prices Google has announced for a later date: (first day, new price), in date order.
PRICE_CHANGES: dict[str, list[tuple[date, Price]]] = {
    "gemini-3.8-flash": [(date(2027, 1, 1), Price(1.50, 7.50))],
    "gemini-3.6-flash": [(date(2027, 1, 1), Price(1.50, 7.50))],
}
FREE = ("offline-planner",)


def price_on(model: str, on: date | None = None) -> Price | None:
    """The model's price in force on `on` (today's table when no date is given)."""
    price = PRICES.get(model)
    for start, later in PRICE_CHANGES.get(model, []):
        if on is not None and on >= start:
            price = later
    return price


def next_change(model: str, after: date) -> tuple[date, Price] | None:
    """The next announced price change after `after`, if any."""
    return next(((d, p) for d, p in PRICE_CHANGES.get(model, []) if d > after), None)


def cost_usd(model: str, tokens: dict | None, on: date | None = None) -> float | None:
    """Text tokens ({"prompt", "output"}) at the model's rates on `on`; None when unknown."""
    if model in FREE:
        return 0.0
    price = price_on(model, on)
    if price is None or tokens is None:
        return None
    prompt = tokens.get("prompt") or 0
    output = tokens.get("output") or 0
    return (prompt * price.text_in + output * price.text_out) / 1_000_000


def live_cost_from_tokens(model: str, by_modality: dict) -> float | None:
    """A live session's cost from the tokens the API reported for each modality
    ({"in": {"text", "audio", "video", "image"}, "out": {"text", "audio"}}); None when the model
    has no per-token audio price. Exact where live_cost_usd's per-minute figures are an estimate."""
    price = PRICES.get(model)
    if price is None or price.audio_in is None:
        return None
    sent, said = by_modality.get("in", {}), by_modality.get("out", {})
    usd = (
        sent.get("text", 0) * price.text_in
        + sent.get("audio", 0) * price.audio_in
        + (sent.get("video", 0) + sent.get("image", 0)) * (price.video_in or 0)
        + said.get("text", 0) * price.text_out
        + said.get("audio", 0) * (price.audio_out or 0)
    )
    return usd / 1_000_000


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
