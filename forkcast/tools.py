"""Agent tools for one live session of one user, bound to the store, the nutrition client
and the clock.

The function names and docstrings become the tool declarations the model sees.

The model sees, the database counts: log_meal and update_meal never take calorie numbers
from the model. They recompute each item from this session's last lookup_nutrition result
for that food. Lookups live only in the session that made them and expire after 30 minutes.

Every tool checks its own input: ADK passes arguments it could not validate straight
through, so a bad call comes back as an error the model can act on, never an exception.
A write for a user who deleted their data during the session is refused the same way.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Literal, get_args

from pydantic import BaseModel, Field

from forkcast.nutrition import FALLBACK_SPREAD, MATCH_SPREAD, kcal_range
from forkcast.store import WATER_ML_MAX, WATER_ML_MIN, UnknownUser

DUPLICATE_WINDOW = timedelta(minutes=2)
LOOKUP_TTL = timedelta(minutes=30)
GRAMS_MIN, GRAMS_MAX = 1, 2000
FALLBACK_MIN, FALLBACK_MAX = 0, 900
USER_GONE = "This user no longer exists (their data was deleted), so nothing was saved."

Label = Literal["breakfast", "lunch", "dinner", "snack"]
Source = Literal["live", "photo", "label", "voice"]
Kind = Literal["habit", "preference", "allergy", "goal", "fact"]  # store.MEMORY_KINDS
LABELS, SOURCES, KINDS = get_args(Label), get_args(Source), get_args(Kind)


class FoodPortion(BaseModel):
    food: str = Field(
        min_length=1,
        description='Food name as a nutrition database writes it, e.g. "white rice, cooked".',
    )
    grams: float = Field(ge=GRAMS_MIN, le=GRAMS_MAX, description="Your portion estimate in grams.")
    fallback_kcal_per_100g: float = Field(
        ge=FALLBACK_MIN,
        le=FALLBACK_MAX,
        description="Your own kcal per 100 g estimate, used only if the database has no match.",
    )


class MealItem(BaseModel):
    food: str = Field(min_length=1, description="The food name exactly as you looked it up.")
    grams: float = Field(ge=GRAMS_MIN, le=GRAMS_MAX, description="Portion in grams.")


class _BadInput(ValueError):
    pass


def _food_key(food: str) -> str:
    return food.strip().lower()


def _as_dict(item: Any) -> dict:
    if hasattr(item, "model_dump"):
        return item.model_dump()
    if isinstance(item, dict):
        return item
    raise _BadInput(f"each item must be an object with food and grams, got {item!r}")


def _number(row: dict, field: str, food: str, low: float, high: float) -> float:
    try:
        value = float(row[field])
    except KeyError:
        raise _BadInput(f"{field} is missing for {food!r}") from None
    except (TypeError, ValueError):
        raise _BadInput(f"{field} for {food!r} must be a number, got {row[field]!r}") from None
    if not low <= value <= high:
        raise _BadInput(f"{field} for {food!r} must be from {low:g} to {high:g}, got {value:g}")
    return value


def _check_items(items: Any, with_fallback: bool) -> list[dict]:
    """Clean rows ({food, grams[, fallback_kcal_per_100g]}) or _BadInput naming the problem."""
    if not isinstance(items, list) or not items:
        raise _BadInput("items must list at least one food")
    rows = []
    for item in items:
        raw = _as_dict(item)
        food = str(raw.get("food") or "").strip()
        if not food:
            raise _BadInput("every item needs a food name")
        row = {"food": food, "grams": _number(raw, "grams", food, GRAMS_MIN, GRAMS_MAX)}
        if with_fallback:
            row["fallback_kcal_per_100g"] = _number(
                raw, "fallback_kcal_per_100g", food, FALLBACK_MIN, FALLBACK_MAX
            )
        rows.append(row)
    return rows


def make_tools(store, nutrition, clock, user_id: str) -> list:
    """A fresh set of tools for one live session of `user_id`."""
    # food key -> (lookup result, when it was looked up)
    last_lookup: dict[str, tuple[dict, datetime]] = {}

    def fresh_lookup(food: str) -> dict | None:
        found = last_lookup.get(_food_key(food))
        if found is None or clock.now() - found[1] > LOOKUP_TTL:
            return None
        return found[0]

    def price(rows: list[dict]) -> tuple[list[dict], dict] | str:
        """Price meal rows from this session's lookups, or an error naming the missing foods."""
        missing = [r["food"] for r in rows if fresh_lookup(r["food"]) is None]
        if missing:
            return f"Call lookup_nutrition first for: {', '.join(missing)}."
        priced = []
        all_matched = True
        for r in rows:
            found = fresh_lookup(r["food"]) or {}
            matched = found.get("source") == "fooddata_central"
            all_matched = all_matched and matched
            low, high = kcal_range(
                found["kcal_per_100g"], r["grams"], MATCH_SPREAD if matched else FALLBACK_SPREAD
            )
            priced.append(
                {
                    "food": r["food"],
                    "grams": r["grams"],
                    "kcal_low": low,
                    "kcal_high": high,
                    "fdc_id": found.get("fdc_id"),
                }
            )
        totals = {
            "kcal_low": sum(p["kcal_low"] for p in priced),
            "kcal_high": sum(p["kcal_high"] for p in priced),
            "confidence": "high" if all_matched else "low",
        }
        return priced, totals

    async def lookup_nutrition(items: list[FoodPortion]) -> dict:
        """Look up calories for everything on the plate, in one call.

        Call this once per plate, listing every food you can see, before saying any
        calorie number. Call it again for the whole plate if you correct a food or a
        portion.

        Args:
            items: Every food on the plate. For each: the food name the way a nutrition
                database writes it, food first, then how it is cooked ("white rice,
                cooked", "white bread, toasted", "egg, boiled", "chicken biryani"); your
                portion estimate in grams (1 to 2000); and your own best estimate of kcal
                per 100 g (0 to 900), used only if the nutrition database has no match.

        Returns:
            Per-food results, plus plate_kcal_low and plate_kcal_high for the whole plate
            and its confidence. Say the plate range, never a single number; if confidence
            is low, call it a rough estimate. If an item is invalid, an error says why and
            nothing is priced.
        """
        try:
            portions = _check_items(items, with_fallback=True)
        except _BadInput as e:
            return {"error": f"{e}. Nothing was priced; fix the items and call again."}
        results = await asyncio.gather(
            *(nutrition.lookup(p["food"], p["grams"], p["fallback_kcal_per_100g"]) for p in portions)
        )
        now = clock.now()
        for p, r in zip(portions, results, strict=True):
            last_lookup[_food_key(p["food"])] = (r, now)
        all_matched = all(r.get("source") == "fooddata_central" for r in results)
        return {
            "items": results,
            "plate_kcal_low": sum(r["kcal_low"] for r in results),
            "plate_kcal_high": sum(r["kcal_high"] for r in results),
            "confidence": "high" if all_matched else "low",
        }

    async def log_meal(items: list[MealItem], label: Label, source: Source = "live") -> dict:
        """Save a meal the user has confirmed. Only call this after the user says yes.

        Every food must have been looked up with lookup_nutrition in the last 30 minutes;
        the calories are taken from those lookups, scaled to the grams given here.

        Args:
            items: Every food in the meal, named exactly as you looked it up, with its
                portion in grams (1 to 2000).
            label: breakfast, lunch, dinner or snack, from the time of day and the
                user's usual meal times.
            source: live (seen on camera), photo, label (a nutrition label) or voice (the
                user told you).

        Returns:
            meal_id, whether it was a duplicate of a meal logged in the last 2 minutes,
            and the meal's calorie range. If a food was not looked up, or the input is
            invalid, nothing is saved and an error says why.
        """
        if label not in LABELS:
            return {"logged": False, "error": f"label must be one of {', '.join(LABELS)}. Nothing was saved."}
        if source not in SOURCES:
            return {
                "logged": False,
                "error": f"source must be one of {', '.join(SOURCES)}. Nothing was saved.",
            }
        try:
            rows = _check_items(items, with_fallback=False)
        except _BadInput as e:
            return {"logged": False, "error": f"{e}. Nothing was saved."}
        result = price(rows)
        if isinstance(result, str):
            return {"logged": False, "error": f"{result} Nothing was saved."}
        priced, totals = result

        now = clock.now()
        existing = store.find_recent_duplicate(
            user_id, [p["food"] for p in priced], since=now - DUPLICATE_WINDOW
        )
        if existing is not None:
            return {"meal_id": existing, "duplicate": True, **totals}
        try:
            meal_id = store.add_meal(
                user_id,
                eaten_at=now,
                logged_at=now,
                label=label,
                source=source,
                items=priced,
                confidence=totals["confidence"],
            )
        except UnknownUser:
            return {"logged": False, "error": USER_GONE}
        return {"meal_id": meal_id, "duplicate": False, **totals}

    async def update_meal(meal_id: int, items: list[MealItem]) -> dict:
        """Correct a meal that is already logged, after you re-estimated it.

        Use this when a better view shows a logged meal was a different food or a
        different portion, and the user agrees to fix it. Call lookup_nutrition for the
        corrected plate first; this replaces the meal's foods and re-prices them from
        those lookups.

        Args:
            meal_id: The meal_id log_meal returned (also listed with today's meals).
            items: The full corrected list of foods, named exactly as you looked them up,
                with grams (1 to 2000).

        Returns:
            The meal_id and its new calorie range, or an error saying why nothing changed.
        """
        try:
            rows = _check_items(items, with_fallback=False)
        except _BadInput as e:
            return {"updated": False, "error": f"{e}. Nothing was changed."}
        result = price(rows)
        if isinstance(result, str):
            return {"updated": False, "error": f"{result} Nothing was changed."}
        priced, totals = result
        try:
            found = store.update_meal(user_id, int(meal_id), priced, totals["confidence"])
        except UnknownUser:
            return {"updated": False, "error": USER_GONE}
        except (TypeError, ValueError, OverflowError):  # OverflowError: past SQLite's int64 range
            found = False
        if not found:
            return {"updated": False, "error": f"There is no meal {meal_id} in this user's log."}
        return {"meal_id": int(meal_id), "updated": True, **totals}

    async def log_water(ml: int) -> dict:
        """Log water the user drank. A glass is about 250 ml, a bottle about 500 ml.

        Args:
            ml: How much they drank, in ml (50 to 2000).

        Returns:
            Today's water total and the user's daily goal, both in ml.
        """
        try:
            amount = float(ml)
            if not amount.is_integer():
                raise ValueError
            store.add_water(user_id, clock.now(), int(amount))
        except UnknownUser:
            return {"logged": False, "error": USER_GONE}
        except (TypeError, ValueError):
            limits = f"{WATER_ML_MIN} to {WATER_ML_MAX}"
            return {"logged": False, "error": f"ml must be a whole number from {limits}. Nothing was saved."}
        summary = store.today_summary(user_id, clock.now().date())
        return {"logged": True, "water_ml": summary["water_ml"], "water_goal_ml": summary["water_goal_ml"]}

    async def get_today_summary() -> dict:
        """What the user has logged today: meals (with meal_id, foods and calorie ranges),
        the day's total calorie range, water drunk and the water goal in ml."""
        return store.today_summary(user_id, clock.now().date())

    async def remember(text: str, kind: Kind) -> dict:
        """Remember something about the user's eating for later sessions.

        Only for things the user told you that will help later: a habit, a preference,
        an allergy, a goal or a useful fact. Never save guesses, and never anything
        sensitive they did not ask you to keep.

        Args:
            text: One short sentence in the third person, e.g. "Takes chai with no sugar."
                (at most 200 characters).
            kind: habit, preference, allergy, goal or fact.

        Returns:
            The memory_id, or an error saying why nothing was saved.
        """
        if kind not in KINDS:
            return {"remembered": False, "error": f"kind must be one of {', '.join(KINDS)}."}
        try:
            memory_id = store.add_memory(user_id, kind, text, clock.now())
        except UnknownUser:
            return {"remembered": False, "error": USER_GONE}
        except (TypeError, ValueError) as e:
            return {"remembered": False, "error": f"{e}. Nothing was saved."}
        return {"remembered": True, "memory_id": memory_id}

    async def forget(memory_id: int) -> dict:
        """Forget one thing you remembered about the user, when they ask you to.

        Args:
            memory_id: The number shown next to the memory in your notes.

        Returns:
            Whether it was forgotten.
        """
        try:
            forgotten = store.delete_memory(user_id, int(memory_id))
        except (TypeError, ValueError, OverflowError):  # OverflowError: past SQLite's int64 range
            forgotten = False
        if not forgotten:
            return {"forgotten": False, "error": f"There is no memory {memory_id} for this user."}
        return {"forgotten": True}

    async def update_profile(
        name: str | None = None,
        water_goal_ml: int | None = None,
        wake_time: str | None = None,
        sleep_time: str | None = None,
        diet: str | None = None,
        allergies: str | None = None,
    ) -> dict:
        """Save the user's profile details. Pass only the fields you learned; the others
        keep their values.

        Args:
            name: What the user wants to be called.
            water_goal_ml: Daily water goal in ml (500 to 5000; 2000 if they are unsure).
            wake_time: When they usually get up, 24-hour HH:MM, e.g. "07:00".
            sleep_time: When they usually go to sleep, 24-hour HH:MM, e.g. "23:00".
            diet: How they eat in a few words, e.g. "vegetarian", "no pork".
            allergies: Food allergies in a few words, e.g. "peanuts, shellfish".

        Returns:
            The saved profile, or an error saying why nothing changed.
        """
        given = {
            k: v
            for k, v in {
                "name": name,
                "water_goal_ml": water_goal_ml,
                "wake_time": wake_time,
                "sleep_time": sleep_time,
                "diet": diet,
                "allergies": allergies,
            }.items()
            if v is not None
        }
        if not given:
            return {"updated": False, "error": "Pass at least one field to save."}
        if isinstance(given.get("water_goal_ml"), float) and given["water_goal_ml"].is_integer():
            given["water_goal_ml"] = int(given["water_goal_ml"])
        try:
            profile = store.update_profile(user_id, **given)
        except UnknownUser:
            return {"updated": False, "error": USER_GONE}
        except ValueError as e:
            return {"updated": False, "error": f"{e}. Nothing was changed."}
        return {"updated": True, "profile": profile}

    return [
        lookup_nutrition,
        log_meal,
        update_meal,
        log_water,
        get_today_summary,
        remember,
        forget,
        update_profile,
    ]
