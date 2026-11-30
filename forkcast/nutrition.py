"""Calories and macros from USDA FoodData Central, as a range.

The model sees, the database counts: when FoodData Central has a match, its numbers win.
When it doesn't (no match, rate limit, network error) the model's own per-100 g estimate is
used, marked low confidence, with a wider range.
"""

import logging
import math
import re
from datetime import datetime, timedelta

import httpx

from forkcast.clock import Clock, SystemClock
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
# FoodData Central nutrient numbers
KCAL, PROTEIN, FAT, CARBS = "208", "203", "204", "205"


def _round10(x: float) -> int:
    return int(math.floor(x / 10 + 0.5) * 10)


def kcal_range(kcal_per_100g: float, grams: float, spread: float) -> tuple[int, int]:
    kcal = kcal_per_100g * grams / 100
    return _round10(kcal * (1 - spread)), _round10(kcal * (1 + spread))


def _parse_food(food: dict) -> dict | None:
    nutrients = {}
    for n in food.get("foodNutrients", []):
        num = str(n.get("nutrientNumber", ""))
        if num == KCAL and str(n.get("unitName", "")).upper() != "KCAL":
            continue
        if num in (KCAL, PROTEIN, FAT, CARBS) and n.get("value") is not None:
            nutrients[num] = float(n["value"])
    if KCAL not in nutrients:
        return None
    return {
        "fdc_id": food.get("fdcId"),
        "matched_name": food.get("description"),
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
        self, api_key: str, store: Store, http: httpx.AsyncClient | None = None, clock: Clock | None = None
    ):
        self.api_key = api_key
        self.store = store
        self._owns_http = http is None
        self.http = http or httpx.AsyncClient(timeout=2.5)
        self.clock = clock or SystemClock()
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
            resp = await self.http.post(
                FDC_SEARCH_URL,
                headers={"X-Api-Key": self.api_key},
                json={"query": query, "pageSize": PAGE_SIZE, "dataType": DATA_TYPES},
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
            foods = resp.json().get("foods", [])
        except ValueError:
            log.warning("FoodData Central returned non-JSON")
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
        match = self.store.cache_get(key)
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
