"""Calories and macros from USDA FoodData Central, as a range.

The model sees, the database counts: when FoodData Central has a match, its numbers win.
When it doesn't (no match, rate limit, network error, a malformed answer) the model's own
per-100 g estimate is used, marked low confidence, with a wider range.

A search is tried up to three times with backoff on a timeout, a connection error, 429 or 5xx,
as many as fit in a strict 4.5 s budget (forkcast.retry): fast failures get all three, two slow
timeouts use it up. Searches for a plate's foods run at the same time, so the whole lookup
waits at most about 4.5 s. After it still fails, the API is skipped for 5 minutes. A
malformed answer, or a result with missing or non-numeric fields, is skipped, never fatal.
"""

import asyncio
import logging
import math
import re
import unicodedata
from datetime import datetime, timedelta

import httpx

from forkcast.clock import Clock, SystemClock
from forkcast.retry import RetryPolicy, send_with_retries
from forkcast.store import Store

log = logging.getLogger(__name__)

FDC_SEARCH_URL = "https://api.nal.usda.gov/fdc/v1/foods/search"
DATA_TYPES = ["Survey (FNDDS)", "SR Legacy", "Foundation"]
PAGE_SIZE = 25  # plain cooked white rice was result #11 for "white rice"
STOPWORDS = {"and", "with", "or", "of", "the", "a", "in", "on", "as", "to"}
# Words that describe the usual form of a food; they don't make a result a different food.
NEUTRAL = {"cooked", "raw", "ns", "nfs", "type", "fat", "no", "added", "whole", "plain", "regular"}
MATCH_SPREAD = 0.15
FALLBACK_SPREAD = 0.30
SKIP_AFTER_FAILURE = timedelta(minutes=5)
FDC_TIMEOUT_S = 2.0
FDC_RETRY = RetryPolicy(
    attempts=3,
    base_delay=0.25,
    max_delay=1.0,
    budget_s=4.5,
    attempt_timeout_s=FDC_TIMEOUT_S,
    min_attempt_s=0.5,  # a last, shorter try when at least this much of the budget is left
)
# FoodData Central nutrient numbers
KCAL, PROTEIN, FAT, CARBS = "208", "203", "204", "205"


def _round10(x: float) -> int:
    return int(math.floor(x / 10 + 0.5) * 10)


def kcal_range(kcal_per_100g: float, grams: float, spread: float) -> tuple[int, int]:
    kcal = kcal_per_100g * grams / 100
    return _round10(kcal * (1 - spread)), _round10(kcal * (1 + spread))


MAX_KCAL_PER_100G = 900  # pure fat; anything above is not a real food value
MAX_NAME_WORDS = 8
_NAME_MARKS = set(" ,()%/'-&+\u2019")


def _name_char(ch: str) -> bool:
    """A character a food name may hold: a Latin letter (accents too), a digit or a name mark."""
    if ch.isascii():
        return ch.isalnum() or ch in _NAME_MARKS
    return ch in _NAME_MARKS or (ch.isalpha() and "LATIN" in unicodedata.name(ch, ""))


def clean_name(description: str) -> str:
    """A result's description as plain food words, so text in a search result can't talk to the
    model: it stops at the first character a food name doesn't use (a sentence break in any
    script, a dash, a line break), and keeps at most 8 words and 80 characters."""
    end = next((i for i, ch in enumerate(description) if not _name_char(ch)), len(description))
    return " ".join(description[:end].split()[:MAX_NAME_WORDS])[:80].strip(" ,")


def _amount(value) -> float | None:
    """A finite, non-negative number, or None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) and value >= 0 else None


def _safe_match(row) -> dict | None:
    """A match from the cache or a search, checked on the way out: rows cached before these
    checks existed are treated like new ones. None when its calories can't be used."""
    if not isinstance(row, dict):
        return None
    kcal = _amount(row.get("kcal_per_100g"))
    if kcal is None or kcal > MAX_KCAL_PER_100G:
        return None
    fdc_id, name = row.get("fdc_id"), row.get("matched_name")
    return {
        "fdc_id": fdc_id if type(fdc_id) is int else None,
        "matched_name": clean_name(name) if isinstance(name, str) else None,
        "kcal_per_100g": kcal,
        "protein_g": _amount(row.get("protein_g")),
        "carbs_g": _amount(row.get("carbs_g")),
        "fat_g": _amount(row.get("fat_g")),
    }


def _parse_food(food) -> dict | None:
    """The numbers Forkcast needs from one search result, or None when it is malformed: not an
    object, no text description, no nutrient list, or no finite kcal value."""
    if not isinstance(food, dict) or not isinstance(food.get("description"), str):
        return None
    raw = food.get("foodNutrients")
    if not isinstance(raw, list):
        return None
    nutrients = {}
    for n in raw:
        if not isinstance(n, dict):
            continue
        num = str(n.get("nutrientNumber", ""))
        if num == KCAL and str(n.get("unitName", "")).upper() != "KCAL":
            continue
        if num in (KCAL, PROTEIN, FAT, CARBS) and n.get("value") is not None:
            try:
                value = float(n["value"])
            except (TypeError, ValueError):
                continue
            if math.isfinite(value) and value >= 0:
                nutrients[num] = value
    if nutrients.get(KCAL, 0) > MAX_KCAL_PER_100G:
        return None
    if KCAL not in nutrients:
        return None
    return {
        "fdc_id": food["fdcId"] if type(food.get("fdcId")) is int else None,
        "matched_name": clean_name(food["description"]),
        "kcal_per_100g": nutrients[KCAL],
        "protein_g": nutrients.get(PROTEIN),
        "carbs_g": nutrients.get(CARBS),
        "fat_g": nutrients.get(FAT),
    }


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z]+", text.lower()) if w not in STOPWORDS]


def _forms(word: str) -> set[str]:
    forms = {word}
    for suffix in ("ies", "ied"):
        if word.endswith(suffix) and len(word) - 3 + 1 >= 3:
            forms.add(word[:-3] + "y")
    for suffix in ("es", "ed", "s", "d"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            forms.add(word[: -len(suffix)])
    return forms


def _same_word(a: str, b: str) -> bool:
    return bool(_forms(a) & _forms(b))


def _pick(query: str, foods: list[dict]) -> dict | None:
    """The result that is the same food as the query, with the fewest extra words.

    FoodData Central ranks by text relevance, so its first hit for "white rice" is
    "Beans and white rice" and for "banana" it is banana powder. A result counts only if
    its first word is one of the query's words (the same main food) and it contains every
    query word; then the one with the fewest extra words wins, ties in FDC's order.
    """
    q = _words(query)
    if not q:
        return None
    best, best_extra = None, None
    for food in foods:
        parsed = _parse_food(food)
        if parsed is None:
            continue
        d = _words(str(food.get("description") or ""))
        if not d or not any(_same_word(d[0], w) for w in q):
            continue
        if not all(any(_same_word(w, x) for x in d) for w in q):
            continue
        extra = sum(1 for x in d if x not in NEUTRAL and not any(_same_word(x, w) for w in q))
        if best_extra is None or extra < best_extra:
            best, best_extra = parsed, extra
    return best


class NutritionClient:
    def __init__(
        self,
        api_key: str,
        store: Store,
        http: httpx.AsyncClient | None = None,
        clock: Clock | None = None,
        sleep=asyncio.sleep,
    ):
        self.api_key = api_key
        self.store = store
        self._owns_http = http is None
        self.http = http or httpx.AsyncClient(timeout=FDC_TIMEOUT_S)
        self.clock = clock or SystemClock()
        self._sleep = sleep
        self._skip_until: datetime | None = None

    async def aclose(self) -> None:
        """Close the HTTP client if this client made it (a given one belongs to its caller)."""
        if self._owns_http:
            await self.http.aclose()

    def _failed(self) -> None:
        # Don't keep the user waiting on a rate-limited or unreachable API.
        self._skip_until = self.clock.now() + SKIP_AFTER_FAILURE

    async def _search(self, query: str) -> dict | None:
        if self._skip_until and self.clock.now() < self._skip_until:
            return None
        try:
            resp = await send_with_retries(
                lambda: self.http.post(
                    FDC_SEARCH_URL,
                    headers={"X-Api-Key": self.api_key},
                    json={"query": query, "pageSize": PAGE_SIZE, "dataType": DATA_TYPES},
                ),
                FDC_RETRY,
                sleep=self._sleep,
            )
        except httpx.HTTPError as e:
            # No food names at INFO and above: what someone eats is health data.
            log.warning("FoodData Central lookup failed: %s", type(e).__name__)
            self._failed()
            return None
        if resp.status_code != 200:
            log.warning("FoodData Central lookup failed: HTTP %s", resp.status_code)
            self._failed()
            return None
        try:
            data = resp.json()
        except ValueError:
            log.warning("FoodData Central returned non-JSON")
            return None
        foods = data.get("foods", []) if isinstance(data, dict) else None
        if not isinstance(foods, list):
            log.warning("FoodData Central returned an unexpected shape")
            return None
        match = _pick(query, foods)
        if match is None:
            log.debug("FoodData Central: no good match for %r; using the model's estimate", query)
        else:
            log.debug(
                "FoodData Central: %r -> %r (%.0f kcal/100 g)",
                query,
                match["matched_name"],
                match["kcal_per_100g"],
            )
        return match

    async def lookup(self, food: str, grams: float, fallback_kcal_per_100g: float) -> dict:
        key = food.strip().lower()
        match = _safe_match(self.store.cache_get(key))
        if match is None:
            match = await self._search(key)
            if match is not None:
                self.store.cache_put(key, match)

        if match is not None:
            low, high = kcal_range(match["kcal_per_100g"], grams, MATCH_SPREAD)
            scale = grams / 100

            def per(v):
                return round(v * scale, 1) if v is not None else None

            return {
                "food": food,
                "grams": grams,
                "kcal_low": low,
                "kcal_high": high,
                "kcal_per_100g": match["kcal_per_100g"],
                "protein_g": per(match["protein_g"]),
                "carbs_g": per(match["carbs_g"]),
                "fat_g": per(match["fat_g"]),
                "fdc_id": match["fdc_id"],
                "matched_name": match["matched_name"],
                "confidence": "high",
                "source": "fooddata_central",
            }

        low, high = kcal_range(fallback_kcal_per_100g, grams, FALLBACK_SPREAD)
        return {
            "food": food,
            "grams": grams,
            "kcal_low": low,
            "kcal_high": high,
            "kcal_per_100g": float(fallback_kcal_per_100g),
            "protein_g": None,
            "carbs_g": None,
            "fat_g": None,
            "fdc_id": None,
            "matched_name": None,
            "confidence": "low",
            "source": "model_estimate",
        }
