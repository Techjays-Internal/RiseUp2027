"""Multi-image kitchen inventory detection (fridge, pantry shelves, store room) through any OpenAI-compatible vision model.

Works with Gemini (OpenAI-compatible endpoint), OpenAI, or SubAPI once it supports images.
All photos of one scan are sent in a single request so the model can de-duplicate items
that appear in more than one photo.

LLM calls go through Pydantic AI agents with typed outputs: the model's answer is validated
against ScanResult / ExtrasResult and the model is asked to fix it automatically if it is invalid.
"""

import logging
import time
from typing import Literal

from openai import AsyncOpenAI
from pydantic import BaseModel, Field, field_validator
from pydantic_ai import Agent, BinaryContent
from pydantic_ai.exceptions import (ModelConnectionError, ModelQuotaExceededError, ModelRateLimitError,
                                    ModelServerError, ModelUnavailableError)
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.openai import OpenAIProvider

from . import config

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the vision module of a kitchen restock agent.
You receive one or more photos of the SAME kitchen storage taken at the same time: the fridge, pantry shelves or a
store room (different shelves/angles). Count how many units of each WATCHLIST item are present.

Rules:
- Combine all photos: if the same physical item appears in two photos, count it once.
- Count units as described by each watchlist item (e.g. individual eggs, individual bottles, individual fruits).
  Packaged pantry goods (rice, atta, oil, sugar, dal, tea) are counted in sealed packs/bags/bottles of the
  watchlist size; an opened, partly used pack counts as 1 with lower confidence.
- If a watchlist item is not present anywhere and the photos are clear, report quantity 0.
- Shelves can be deep: items may stand in rows behind the front row, stacked, or behind other products.
  Count only what you can see, never guess hidden units. If more units could be hidden behind or under
  what you see (a back row you can't see into, a tight stack, a crate or box), set possibly_hidden=true
  for that item, lower its confidence, and use "partial" visibility unless another photo shows the back.
- confidence (0-1) per item = how sure you are the quantity is exactly right.
- image_visibility for the whole scan:
    "clear"   = the contents are well lit and visible,
    "partial" = some areas are cut off, blocked or blurry,
    "poor"    = too dark/blurred/obstructed to count reliably.
- List other recognisable products that are NOT on the watchlist under other_products.
- In items, use each watchlist name exactly as given; evidence is a short note of what you saw.
- notes: one short sentence about the scan."""


class ItemCount(BaseModel):
    name: str
    quantity: int = Field(ge=0)
    confidence: float = Field(ge=0, le=1)
    evidence: str = ""
    possibly_hidden: bool = False  # more units may stand behind/under the visible ones (deep shelves)

    @field_validator("confidence", mode="before")
    @classmethod
    def _pct(cls, v):
        v = float(v)
        return v / 100 if v > 1 else v


class OtherProduct(BaseModel):
    name: str
    quantity: int = 1


class ScanResult(BaseModel):
    items: list[ItemCount] = []
    image_visibility: Literal["clear", "partial", "poor"]
    other_products: list[OtherProduct] = []
    notes: str = ""

    @field_validator("image_visibility", mode="before")
    @classmethod
    def _vis(cls, v):
        v = str(v).lower().strip()
        return v if v in ("clear", "partial", "poor") else "poor"


_client: AsyncOpenAI | None = None
_model: OpenAIChatModel | None = None


def get_client() -> AsyncOpenAI:
    """Raw OpenAI-compatible client (used directly by the hand-written agent loop)."""
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            base_url=config.LLM_BASE_URL,
            api_key=config.LLM_API_KEY or "local-dev",
            timeout=config.LLM_TIMEOUT_SECONDS,
            max_retries=config.LLM_MAX_RETRIES,
        )
    return _client


_vision_models: list[tuple[str, OpenAIChatModel]] | None = None

# Worth trying the next model: overloaded/unavailable, rate limit, per-model daily quota, server or network error.
_TRANSIENT = (ModelUnavailableError, ModelRateLimitError, ModelQuotaExceededError, ModelServerError,
              ModelConnectionError)


def _get_vision_models() -> list[tuple[str, OpenAIChatModel]]:
    """Photo-reading models in the order to try: VISION_MODEL, then VISION_FALLBACK_MODELS. Few retries per
    model, so an overloaded model hands over quickly instead of making the user wait through backoff."""
    global _vision_models
    if _vision_models is None:
        client = AsyncOpenAI(base_url=config.VISION_BASE_URL, api_key=config.VISION_API_KEY or "local-dev",
                             timeout=config.LLM_TIMEOUT_SECONDS, max_retries=config.VISION_MAX_RETRIES)
        names = [config.VISION_MODEL] + [m for m in config.VISION_FALLBACK_MODELS if m != config.VISION_MODEL]
        _vision_models = [(n, OpenAIChatModel(n, provider=OpenAIProvider(openai_client=client))) for n in names]
    return _vision_models


def _get_model() -> OpenAIChatModel:
    """One OpenAI-compatible model shared by all Pydantic AI agents (Gemini today, SubAPI/OpenAI by .env)."""
    global _model
    if _model is None:
        profile = None if config.LLM_STRICT_TOOLS else OpenAIModelProfile(openai_supports_strict_tool_definition=False)
        _model = OpenAIChatModel(config.LLM_MODEL, provider=OpenAIProvider(openai_client=get_client()), profile=profile)
    return _model


def _map_to_watchlist(result: ScanResult, watchlist: list[dict]) -> dict:
    by_name = {i.name.strip().lower(): i for i in result.items}
    items = []
    for w in watchlist:
        hit = by_name.get(w["name"].lower())
        if hit is None:  # tolerate small naming differences
            hit = next((i for n, i in by_name.items() if w["name"].lower() in n or n in w["name"].lower()), None)
        items.append({
            "id": w["id"],
            "name": w["name"],
            "quantity": hit.quantity if hit else None,
            "confidence": hit.confidence if hit else 0.0,
            "evidence": hit.evidence if hit else "not reported by model",
            "possibly_hidden": hit.possibly_hidden if hit else False,
        })
    return {
        "items": items,
        "image_visibility": result.image_visibility,
        "other_products": [o.model_dump() for o in result.other_products],
        "notes": result.notes,
    }


vision_agent = Agent(
    name="fridge_vision",
    output_type=ScanResult,
    instructions=SYSTEM_PROMPT,
    retries=2,
    defer_model_check=True,
)


async def analyze_llm(images: list[tuple[bytes, str]], watchlist: list[dict]) -> dict:
    wl_text = "\n".join(
        f'- "{w["name"]}"' + (f' (sold as {w["size"]})' if w["size"] else "") for w in watchlist
    )
    prompt: list = [f"WATCHLIST:\n{wl_text}\n\n{len(images)} photo(s) of the kitchen storage follow. Count each watchlist item."]
    prompt += [BinaryContent(data=data, media_type=mime) for data, mime in images]
    t = time.perf_counter()
    models = _get_vision_models()
    failures = []
    for i, (name, model) in enumerate(models):
        try:
            run = await vision_agent.run(prompt, model=model)
            break
        except _TRANSIENT as e:
            failures.append(f"{name}: {type(e).__name__}")
            log.warning("vision model %s failed (%s)%s", name, type(e).__name__,
                        " - trying the next one" if i + 1 < len(models) else "")
    else:
        raise RuntimeError("the vision model is busy right now (" + "; ".join(failures) + "). "
                           "Please send the photos again in a minute.")
    usage = run.usage  # RunUsage (property in pydantic-ai 2.x)
    return _map_to_watchlist(run.output, watchlist) | {
        "provider": f"llm:{name} (pydantic-ai)" + (f", after {'; '.join(failures)}" if failures else ""),
        "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                  "latency_ms": round((time.perf_counter() - t) * 1000)},
    }


def analyze_mock(watchlist: list[dict]) -> dict:
    return {
        "items": [
            {"id": w["id"], "name": w["name"], "quantity": w["mock_count"], "confidence": 0.95,
             "evidence": "mock value from dashboard"}
            for w in watchlist
        ],
        "image_visibility": "clear",
        "other_products": [],
        "notes": "Mock vision provider (counts set on the dashboard)",
        "provider": "mock",
    }


EXTRAS_PROMPT = """You turn a short chat message into grocery items the user wants added to an Instamart order.
Ignore greetings and anything that is not a grocery request.
- Keep the EXACT product the user named. "apple juice" is apple juice, not apples; "coke zero" is not Coca-Cola;
  "egg noodles" is not eggs; "green apple" stays "green apple". Translate Tamil/Hindi words to English
  ("paal" -> milk, "arisi" -> rice, "muttai"/"anda" -> eggs, "thakkali" -> tomato, "vengayam"/"pyaz" -> onion).
- Only when the item is exactly something on the user's GROCERY LIST below, use that list name and give "quantity"
  as the number of individual units (e.g. "6 more eggs" -> 6, "a dozen eggs" -> 12) with "count_type": "units".
- Otherwise: counted pieces ("2 green apples", "3 lemons") -> "count_type": "units" with the number of pieces;
  packs, bottles, loaves, bags or litres ("2 bread", "1 litre milk", "2 packs of almonds") -> "count_type": "packs"
  with the number of packs (default 1).
"search_query" is a short Instamart search phrase. "size" is a pack size only if stated ("1 litre", "500 g"), else "".
If the message asks for nothing, return an empty items list."""


class ExtraItem(BaseModel):
    name: str = Field(min_length=1)
    quantity: int = 1
    count_type: Literal["units", "packs"] = "packs"
    search_query: str = ""
    size: str = ""

    @field_validator("quantity", mode="before")
    @classmethod
    def _qty(cls, v):
        try:
            return max(1, min(60, int(v or 1)))
        except (TypeError, ValueError):
            return 1

    @field_validator("count_type", mode="before")
    @classmethod
    def _ct(cls, v):
        return "units" if str(v).lower() == "units" else "packs"


class ExtrasResult(BaseModel):
    items: list[ExtraItem] = []


extras_agent = Agent(
    name="grocery_extras",
    output_type=ExtrasResult,
    instructions=EXTRAS_PROMPT,
    retries=2,
    defer_model_check=True,
)


async def parse_extra_items(text: str, watchlist: list[dict] | None = None) -> list[dict]:
    """Extract extra grocery requests from a free-text message (Telegram caption)."""
    if not text or not text.strip():
        return []
    prompt = (
        "GROCERY LIST: " + ", ".join(w["name"] for w in (watchlist or []))
        + "\n\nMESSAGE: " + text.strip()[:1000]
    )
    run = await extras_agent.run(prompt, model=_get_model())
    return [
        {
            "name": it.name.strip(),
            "quantity": it.quantity,
            "count_type": it.count_type,
            "search_query": (it.search_query or it.name).strip(),
            "size": it.size.strip(),
        }
        for it in run.output.items
        if it.name.strip()
    ]
