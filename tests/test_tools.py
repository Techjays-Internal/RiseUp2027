from datetime import UTC, date, datetime

import pytest
from google.adk.tools import FunctionTool

from forkcast.clock import FakeClock
from forkcast.nutrition import FALLBACK_SPREAD, MATCH_SPREAD, kcal_range
from forkcast.store import Store
from forkcast.tools import FoodPortion, LoopGuard, MealItem, make_tools

U = "asha"
DAY = date(2026, 12, 5)
PER_100G = {
    "chicken biryani": (180.0, "fooddata_central", 2709215),
    "raita": (60.0, "model_estimate", None),
    "brown rice, cooked": (120.0, "fooddata_central", 168875),
}


class StubNutrition:
    def __init__(self):
        self.calls = []

    async def lookup(self, food, grams, fallback_kcal_per_100g):
        self.calls.append((food, grams, fallback_kcal_per_100g))
        per100, source, fdc_id = PER_100G.get(
            food.strip().lower(), (fallback_kcal_per_100g, "model_estimate", None)
        )
        low, high = kcal_range(
            per100, grams, MATCH_SPREAD if source == "fooddata_central" else FALLBACK_SPREAD
        )
        return {
            "food": food,
            "grams": grams,
            "kcal_per_100g": per100,
            "source": source,
            "confidence": "high" if source == "fooddata_central" else "low",
            "fdc_id": fdc_id,
            "kcal_low": low,
            "kcal_high": high,
        }


def tools_for(store, nutrition, clock, user_id=U):
    return {t.__name__: t for t in make_tools(store, nutrition, clock, user_id)}


@pytest.fixture
def store():
    s = Store(":memory:")
    s.create_user(U, None)
    s.create_user("sam", "Sam")
    yield s
    s.close()


@pytest.fixture
def env(store):
    clock = FakeClock(datetime(2026, 12, 5, 12, 40, tzinfo=UTC))
    nutrition = StubNutrition()
    return clock, store, nutrition, tools_for(store, nutrition, clock)


ITEMS = [MealItem(food="chicken biryani", grams=300), MealItem(food="raita", grams=100)]


PLATE = [
    FoodPortion(food="chicken biryani", grams=300, fallback_kcal_per_100g=200),
    FoodPortion(food="raita", grams=100, fallback_kcal_per_100g=60),
]


async def looked_up(tools):
    return await tools["lookup_nutrition"](PLATE)


# --- lookup_nutrition ---------------------------------------------------


async def test_lookup_nutrition_prices_the_whole_plate_in_one_call(env):
    # One call per plate means one tool response, so the model answers once (two
    # separate lookups made it say the range twice in the live run).
    _, _, nutrition, tools = env
    res = await looked_up(tools)
    assert nutrition.calls == [("chicken biryani", 300, 200), ("raita", 100, 60)]
    assert [i["food"] for i in res["items"]] == ["chicken biryani", "raita"]
    # the plate total is added up in code, not by the model
    assert (res["plate_kcal_low"], res["plate_kcal_high"]) == (460 + 40, 620 + 80)
    assert res["confidence"] == "low"


async def test_plate_lookups_run_concurrently(store):
    # Live run: FoodData Central connect timeouts ran one after another (~11 s of silence).
    import asyncio
    import time

    class SlowNutrition(StubNutrition):
        async def lookup(self, food, grams, fallback_kcal_per_100g):
            await asyncio.sleep(0.2)
            return await super().lookup(food, grams, fallback_kcal_per_100g)

    clock = FakeClock(datetime(2026, 12, 5, 12, 40, tzinfo=UTC))
    tools = tools_for(store, SlowNutrition(), clock)
    plate = [{"food": f, "grams": 100, "fallback_kcal_per_100g": 100} for f in ("a", "b", "c")]
    start = time.perf_counter()
    res = await tools["lookup_nutrition"](plate)
    assert time.perf_counter() - start < 0.45
    assert [i["food"] for i in res["items"]] == ["a", "b", "c"]


async def test_lookup_nutrition_accepts_plain_dicts(env):
    _, _, _, tools = env
    res = await tools["lookup_nutrition"](
        [{"food": "chicken biryani", "grams": 300, "fallback_kcal_per_100g": 200}]
    )
    assert (res["plate_kcal_low"], res["plate_kcal_high"]) == (460, 620)
    assert res["confidence"] == "high"


@pytest.mark.parametrize(
    "item",
    [
        {"food": "rice", "grams": 0, "fallback_kcal_per_100g": 130},
        {"food": "rice", "grams": 2001, "fallback_kcal_per_100g": 130},
        {"food": "rice", "grams": 150, "fallback_kcal_per_100g": -1},
        {"food": "rice", "grams": 150, "fallback_kcal_per_100g": 901},
        {"food": "  ", "grams": 150, "fallback_kcal_per_100g": 130},
        {"food": "rice", "grams": "a bowl", "fallback_kcal_per_100g": 130},
        {"food": "rice", "grams": 150},
        "rice",
    ],
)
async def test_lookup_nutrition_refuses_bad_items_and_prices_nothing(env, item):
    # ADK passes the raw dict through when it can't build a FoodPortion, so the tool
    # checks again and answers with an error the model can act on.
    _, _, nutrition, tools = env
    good = {"food": "dal", "grams": 200, "fallback_kcal_per_100g": 120}
    res = await tools["lookup_nutrition"]([good, item])
    assert isinstance(res["error"], str) and res["error"]
    assert "items" not in res
    assert nutrition.calls == []


async def test_lookup_nutrition_with_no_items_is_an_error(env):
    _, _, nutrition, tools = env
    res = await tools["lookup_nutrition"]([])
    assert res["error"]
    assert nutrition.calls == []


# --- log_meal ------------------------------------------------------------


async def test_log_meal_saves_and_returns_totals(env):
    clock, store, _, tools = env
    await looked_up(tools)
    res = await tools["log_meal"](ITEMS, "lunch")
    # biryani 540 kcal ±15% → 460–620; raita 60 kcal ±30% → 40–80
    assert res == {
        "meal_id": res["meal_id"],
        "duplicate": False,
        "kcal_low": 500,
        "kcal_high": 700,
        "confidence": "low",
    }
    meals = store.meals_on(U, DAY)
    assert len(meals) == 1
    assert meals[0]["source"] == "live"
    assert meals[0]["items"][0]["fdc_id"] == 2709215
    assert datetime.fromisoformat(meals[0]["eaten_at"]) == clock.now()


async def test_log_meal_saves_for_the_sessions_user_only(store):
    clock = FakeClock(datetime(2026, 12, 5, 12, 40, tzinfo=UTC))
    tools = tools_for(store, StubNutrition(), clock, user_id="sam")
    await looked_up(tools)
    await tools["log_meal"](ITEMS, "lunch")
    assert len(store.meals_on("sam", DAY)) == 1
    assert store.meals_on(U, DAY) == []


async def test_log_meal_ignores_calories_from_the_model(env):
    _, store, _, tools = env
    await looked_up(tools)
    invented = [{"food": "chicken biryani", "grams": 300, "kcal_low": 450, "kcal_high": 550}]
    res = await tools["log_meal"](invented, "lunch")
    assert (res["kcal_low"], res["kcal_high"]) == (460, 620)
    assert store.meals_on(U, DAY)[0]["kcal_low"] == 460


async def test_log_meal_scales_to_the_logged_grams(env):
    _, _, _, tools = env
    await looked_up(tools)
    res = await tools["log_meal"]([MealItem(food="chicken biryani", grams=150)], "snack")
    assert (res["kcal_low"], res["kcal_high"]) == (230, 310)


async def test_log_meal_marks_estimates_low_confidence(env):
    _, store, _, tools = env
    await looked_up(tools)
    res = await tools["log_meal"](ITEMS, "lunch")  # raita came from a model estimate
    assert res["confidence"] == "low"
    assert store.meals_on(U, DAY)[0]["confidence"] == "low"


async def test_log_meal_database_matches_are_high_confidence(env):
    _, store, _, tools = env
    await looked_up(tools)
    res = await tools["log_meal"]([MealItem(food="chicken biryani", grams=300)], "lunch")
    assert res["confidence"] == "high"
    assert store.meals_on(U, DAY)[0]["confidence"] == "high"


async def test_log_meal_without_lookup_is_refused(env):
    _, store, _, tools = env
    res = await tools["log_meal"]([MealItem(food="pizza", grams=200)], "dinner")
    assert res["logged"] is False
    assert "lookup_nutrition" in res["error"]
    assert "pizza" in res["error"]
    assert store.meals_on(U, DAY) == []


async def test_lookups_belong_to_one_session(env):
    # A new live session starts with no lookups, even for the same user.
    clock, store, nutrition, tools = env
    await looked_up(tools)
    other_session = tools_for(store, nutrition, clock)
    res = await other_session["log_meal"](ITEMS, "lunch")
    assert res["logged"] is False
    assert store.meals_on(U, DAY) == []


async def test_lookups_expire_after_30_minutes(env):
    clock, store, _, tools = env
    await looked_up(tools)
    clock.advance(minutes=30)
    assert (await tools["log_meal"](ITEMS, "lunch"))["duplicate"] is False
    clock.advance(minutes=1)
    res = await tools["log_meal"]([MealItem(food="raita", grams=100)], "snack")
    assert res["logged"] is False
    assert "raita" in res["error"]
    assert len(store.meals_on(U, DAY)) == 1


@pytest.mark.parametrize(
    ("items", "label", "source"),
    [
        ([], "lunch", "live"),
        ([{"food": "chicken biryani", "grams": 0}], "lunch", "live"),
        ([{"food": "chicken biryani", "grams": 2500}], "lunch", "live"),
        ([{"food": "chicken biryani"}], "lunch", "live"),
        ([{"food": "chicken biryani", "grams": 300}], "brunch", "live"),
        ([{"food": "chicken biryani", "grams": 300}], "lunch", "telepathy"),
    ],
)
async def test_log_meal_refuses_bad_input_and_saves_nothing(env, items, label, source):
    _, store, _, tools = env
    await looked_up(tools)
    res = await tools["log_meal"](items, label, source)
    assert res["logged"] is False
    assert res["error"]
    assert store.meals_on(U, DAY) == []


async def test_log_meal_twice_is_a_duplicate(env):
    clock, store, _, tools = env
    await looked_up(tools)
    first = await tools["log_meal"](ITEMS, "lunch")
    clock.advance(seconds=30)
    second = await tools["log_meal"](list(reversed(ITEMS)), "lunch")
    assert second["duplicate"] is True
    assert second["meal_id"] == first["meal_id"]
    assert len(store.meals_on(U, DAY)) == 1


async def test_log_meal_after_window_is_new(env):
    clock, store, _, tools = env
    await looked_up(tools)
    await tools["log_meal"](ITEMS, "lunch")
    clock.advance(minutes=3)
    second = await tools["log_meal"](ITEMS, "lunch")
    assert second["duplicate"] is False
    assert len(store.meals_on(U, DAY)) == 2


async def test_log_meal_accepts_plain_dicts(env):
    _, store, _, tools = env
    await tools["lookup_nutrition"]([{"food": "Banana", "grams": 120, "fallback_kcal_per_100g": 90}])
    res = await tools["log_meal"]([{"food": "banana", "grams": 120}], "snack")
    assert res["duplicate"] is False
    assert store.meals_on(U, DAY)[0]["items"][0]["fdc_id"] is None


# --- update_meal -----------------------------------------------------------


async def test_update_meal_reprices_from_the_latest_lookup(env):
    # Logged as biryani; a closer look shows it is brown rice.
    _, store, _, tools = env
    await looked_up(tools)
    logged = await tools["log_meal"](ITEMS, "lunch")
    await tools["lookup_nutrition"](
        [{"food": "brown rice, cooked", "grams": 200, "fallback_kcal_per_100g": 110}]
    )
    res = await tools["update_meal"](logged["meal_id"], [{"food": "brown rice, cooked", "grams": 200}])
    # 120 kcal/100 g × 200 g = 240 kcal ±15% → 204–276 → 200–280 (rounded to 10)
    assert res == {
        "meal_id": logged["meal_id"],
        "updated": True,
        "kcal_low": 200,
        "kcal_high": 280,
        "confidence": "high",
    }
    meal = store.meals_on(U, DAY)[0]
    assert [i["food"] for i in meal["items"]] == ["brown rice, cooked"]
    assert (meal["kcal_low"], meal["kcal_high"]) == (200, 280)


async def test_update_meal_needs_a_lookup(env):
    _, store, _, tools = env
    await looked_up(tools)
    logged = await tools["log_meal"](ITEMS, "lunch")
    res = await tools["update_meal"](logged["meal_id"], [{"food": "quinoa", "grams": 200}])
    assert res["updated"] is False
    assert "lookup_nutrition" in res["error"] and "quinoa" in res["error"]
    assert store.meals_on(U, DAY)[0]["kcal_low"] == 500


async def test_update_meal_of_another_users_meal_is_refused(store):
    clock = FakeClock(datetime(2026, 12, 5, 12, 40, tzinfo=UTC))
    nutrition = StubNutrition()
    sam = tools_for(store, nutrition, clock, user_id="sam")
    await looked_up(sam)
    sams_meal = (await sam["log_meal"](ITEMS, "lunch"))["meal_id"]
    mine = tools_for(store, nutrition, clock)
    await looked_up(mine)
    res = await mine["update_meal"](sams_meal, [{"food": "raita", "grams": 50}])
    assert res["updated"] is False
    assert res["error"]
    assert [i["food"] for i in store.meals_on("sam", DAY)[0]["items"]] == ["chicken biryani", "raita"]


async def test_update_meal_with_no_items_is_an_error(env):
    _, _, _, tools = env
    await looked_up(tools)
    logged = await tools["log_meal"](ITEMS, "lunch")
    res = await tools["update_meal"](logged["meal_id"], [])
    assert res["updated"] is False
    assert res["error"]


# --- water ---------------------------------------------------------------


async def test_log_water_returns_todays_total(env):
    _, store, _, tools = env
    await tools["log_water"](250)
    res = await tools["log_water"](500)
    # names that can't be misread: live run 3 added this drink to a total that already held it
    assert res == {
        "logged": True,
        "this_drink_ml": 500,
        "total_today_ml": 750,
        "goal_ml": 2000,
        "left_to_goal_ml": 1250,
    }
    assert store.today_summary(U, DAY)["water_ml"] == 750


@pytest.mark.parametrize("ml", [0, 49, 2001, "lots"])
async def test_log_water_refuses_bad_amounts(env, ml):
    _, store, _, tools = env
    res = await tools["log_water"](ml)
    assert res["logged"] is False
    assert res["error"]
    assert store.today_summary(U, DAY)["water_ml"] == 0


# --- today ---------------------------------------------------------------


async def test_get_today_summary(env):
    _, _, _, tools = env
    await looked_up(tools)
    await tools["log_meal"](ITEMS, "lunch")
    await tools["log_water"](300)
    summary = await tools["get_today_summary"]()
    assert summary["kcal_low"] == 500
    assert summary["meals"][0]["label"] == "lunch"
    assert summary["water_ml"] == 300
    assert summary["water_goal_ml"] == 2000


# --- memory and profile ----------------------------------------------------


async def test_remember_and_forget(env):
    clock, store, _, tools = env
    res = await tools["remember"]("Takes chai with no sugar.", "preference")
    assert res["remembered"] is True
    assert store.memories(U) == [
        {
            "id": res["memory_id"],
            "kind": "preference",
            "text": "Takes chai with no sugar.",
            "created_at": clock.now().isoformat(),
        }
    ]
    assert (await tools["forget"](res["memory_id"]))["forgotten"] is True
    assert store.memories(U) == []
    again = await tools["forget"](res["memory_id"])
    assert again["forgotten"] is False
    assert again["error"]


@pytest.mark.parametrize(("text", "kind"), [("", "fact"), ("Likes mangoes.", "secret"), ("x" * 201, "fact")])
async def test_remember_refuses_bad_input(env, text, kind):
    _, store, _, tools = env
    res = await tools["remember"](text, kind)
    assert res["remembered"] is False
    assert res["error"]
    assert store.memories(U) == []


@pytest.mark.parametrize("memory_id", [2**63, -(2**63) - 1, 1e300, float("inf")])
async def test_forget_with_an_id_out_of_range_is_an_error_not_a_crash(env, memory_id):
    *_, tools = env
    res = await tools["forget"](memory_id)
    assert res["forgotten"] is False
    assert res["error"]


@pytest.mark.parametrize("meal_id", [2**63, 1e300, float("inf")])
async def test_update_meal_with_an_id_out_of_range_is_an_error_not_a_crash(env, meal_id):
    _, store, _, tools = env
    await looked_up(tools)
    await tools["log_meal"](ITEMS, "lunch")
    res = await tools["update_meal"](meal_id, ITEMS)
    assert res["updated"] is False
    assert res["error"]
    assert len(store.meals_on(U, DAY)) == 1


async def test_forget_cannot_touch_another_users_memory(env):
    clock, store, _, tools = env
    theirs = store.add_memory("sam", "fact", "Works night shifts.", clock.now())
    res = await tools["forget"](theirs)
    assert res["forgotten"] is False
    assert len(store.memories("sam")) == 1


async def test_update_profile_sets_only_the_given_fields(env):
    _, store, _, tools = env
    await tools["update_profile"](name="Asha")
    res = await tools["update_profile"](water_goal_ml=2500, allergies="peanuts")
    assert res["updated"] is True
    assert res["profile"]["name"] == "Asha"
    assert store.get_profile(U) == {
        "name": "Asha",
        "water_goal_ml": 2500,
        "wake_time": "07:00",
        "sleep_time": "23:00",
        "diet": None,
        "allergies": "peanuts",
    }


@pytest.mark.parametrize("fields", [{}, {"water_goal_ml": 50}, {"wake_time": "seven"}])
async def test_update_profile_refuses_bad_input(env, fields):
    _, store, _, tools = env
    before = store.get_profile(U)
    res = await tools["update_profile"](**fields)
    assert res["updated"] is False
    assert res["error"]
    assert store.get_profile(U) == before


# --- after "delete my data" -------------------------------------------------------


async def test_write_tools_refuse_a_user_whose_data_was_deleted(env):
    # The live session can outlive DELETE /api/data; its tools must not write the user back.
    _, store, _, tools = env
    await looked_up(tools)
    logged = await tools["log_meal"](ITEMS, "lunch")
    store.delete_user_data(U)

    results = {
        "log_meal": await tools["log_meal"](ITEMS, "dinner"),
        "update_meal": await tools["update_meal"](logged["meal_id"], ITEMS),
        "log_water": await tools["log_water"](250),
        "remember": await tools["remember"]("Likes mangoes.", "preference"),
        "update_profile": await tools["update_profile"](name="Asha"),
    }
    for name, res in results.items():
        assert "no longer exists" in res.get("error", ""), name
        assert not (res.get("logged") or res.get("updated") or res.get("remembered")), name
    assert not store.has_user(U)
    assert store.today_summary(U, DAY)["meals"] == []
    assert store.today_summary(U, DAY)["water_ml"] == 0
    assert store.memories(U) == []


# --- what the model sees -----------------------------------------------------


def test_tool_declarations(env):
    _, _, _, tools = env
    names = sorted(FunctionTool(t)._get_declaration().name for t in tools.values())
    assert names == [
        "forget",
        "get_today_summary",
        "log_meal",
        "log_water",
        "lookup_nutrition",
        "remember",
        "update_meal",
        "update_profile",
    ]


@pytest.mark.parametrize("name", ["log_meal", "update_meal"])
def test_meal_declarations_have_no_calorie_fields(env, name):
    _, _, _, tools = env
    schema = str(FunctionTool(tools[name])._get_declaration().parameters_json_schema)
    assert "kcal" not in schema


def test_declarations_list_the_allowed_values(env):
    _, _, _, tools = env

    def schema(name):
        return FunctionTool(tools[name])._get_declaration().parameters_json_schema

    log_meal = schema("log_meal")["properties"]
    assert log_meal["label"]["enum"] == ["breakfast", "lunch", "dinner", "snack"]
    assert log_meal["source"]["enum"] == ["live", "photo", "label", "voice"]
    assert schema("remember")["properties"]["kind"]["enum"] == [
        "habit",
        "preference",
        "allergy",
        "goal",
        "fact",
    ]
    portion = schema("lookup_nutrition")["$defs"]["FoodPortion"]["properties"]
    assert (portion["grams"]["minimum"], portion["grams"]["maximum"]) == (1, 2000)
    assert (portion["fallback_kcal_per_100g"]["minimum"], portion["fallback_kcal_per_100g"]["maximum"]) == (
        0,
        900,
    )


class ExplodingNutrition:
    async def lookup(self, food, grams, fallback):
        raise RuntimeError("the nutrition service fell over")

    async def aclose(self):
        pass


async def test_a_tool_that_raises_returns_an_error_the_model_can_act_on(env):
    clock, store, _, _ = env
    tools = tools_for(store, ExplodingNutrition(), clock)
    res = await tools["lookup_nutrition"]([{"food": "rice", "grams": 150, "fallback_kcal_per_100g": 130}])
    assert set(res) == {"error"}
    assert "lookup_nutrition failed (RuntimeError)" in res["error"]
    assert "fell over" not in res["error"]  # the exception text stays out of the model's context


def test_guarded_tools_keep_their_names_and_declarations(env):
    clock, store, nutrition, _ = env
    tools = make_tools(store, nutrition, clock, U)
    names = [t.__name__ for t in tools]
    assert names[:3] == ["lookup_nutrition", "log_meal", "update_meal"]
    assert "Look up calories" in (tools[0].__doc__ or "")
    for tool in tools:
        wrapped = FunctionTool(tool)._get_declaration()
        original = FunctionTool(tool.__wrapped__)._get_declaration()
        assert wrapped == original, tool.__name__
    assert "items" in FunctionTool(tools[0])._get_declaration().parameters_json_schema["properties"]


PLATE_ONE = [{"food": "white rice, cooked", "grams": 150, "fallback_kcal_per_100g": 130}]


async def test_the_same_call_twice_in_a_turn_is_refused_until_the_next_turn(env):
    clock, store, nutrition, _ = env
    guard = LoopGuard()
    tools = {t.__name__: t for t in make_tools(store, nutrition, clock, U, loop_guard=guard)}
    first = await tools["lookup_nutrition"](PLATE_ONE)
    again = await tools["lookup_nutrition"](PLATE_ONE)
    assert "error" not in first
    assert again["repeated"] is True and "already called lookup_nutrition" in again["error"]
    assert len(nutrition.calls) == 1
    guard.new_turn()
    assert "error" not in await tools["lookup_nutrition"](PLATE_ONE)


async def test_a_different_call_or_two_glasses_in_two_turns_is_not_a_loop(env):
    clock, store, nutrition, _ = env
    guard = LoopGuard()
    tools = {t.__name__: t for t in make_tools(store, nutrition, clock, U, loop_guard=guard)}
    assert "error" not in await tools["log_water"](250)
    assert "error" not in await tools["log_water"](300)
    guard.new_turn()
    assert "error" not in await tools["log_water"](250)
    assert store.today_summary(U, clock.now().date())["water_ml"] == 800


async def test_without_a_guard_repeats_are_allowed(env):
    _, _, _, tools = env
    assert "error" not in await tools["log_water"](250)
    assert "error" not in await tools["log_water"](250)


async def test_the_tool_budget_refuses_calls_past_the_cap_and_says_why(env):
    from forkcast.budget import BudgetMeter, RunBudget

    clock, store, nutrition, _ = env
    meter = BudgetMeter(RunBudget(tool_calls_per_turn=2), clock)
    tools = {t.__name__: t for t in make_tools(store, nutrition, clock, U, budget=meter)}
    assert "error" not in await tools["log_water"](100)
    assert "error" not in await tools["log_water"](200)
    refused = await tools["log_water"](300)
    assert refused["budget"] == "turn_tool_calls" and "did not run" in refused["error"]
    assert store.today_summary(U, clock.now().date())["water_ml"] == 300


async def test_a_write_the_budget_refuses_tells_the_model_nothing_was_saved(env):
    from forkcast.budget import BudgetMeter, RunBudget

    clock, store, nutrition, _ = env
    meter = BudgetMeter(RunBudget(tool_calls_per_session=1), clock)
    tools = {t.__name__: t for t in make_tools(store, nutrition, clock, U, budget=meter)}
    assert "error" not in await tools["get_today_summary"]()
    refused = await tools["log_water"](250)
    assert refused["budget"] == "session_tool_calls"
    assert "Nothing was saved" in refused["error"] and "tell the user" in refused["error"]
    read = await tools["get_today_summary"]()
    assert "saved" not in read["error"]  # a read that didn't run has nothing to take back
    assert store.today_summary(U, clock.now().date())["water_ml"] == 0


async def test_a_call_that_raised_may_be_tried_once_more_in_the_same_turn():
    from forkcast.tools import guarded

    guard = LoopGuard()
    calls = []

    async def save(ml: int) -> dict:
        """Stands in for a write that hits a locked database."""
        calls.append(ml)
        raise RuntimeError("database is locked")

    tool = guarded(save, guard)
    first = await tool(250)
    assert "at most once more" in first["error"]
    second = await tool(250)
    assert "repeated" not in second and len(calls) == 2  # the retry the error offered was allowed
    third = await tool(250)
    assert third["repeated"] is True and len(calls) == 2


async def test_a_call_that_returned_an_error_may_be_retried_once_the_cause_is_fixed(env):
    clock, store, nutrition, _ = env
    guard = LoopGuard()
    tools = {t.__name__: t for t in make_tools(store, nutrition, clock, U, loop_guard=guard)}
    meal = [{"food": "white rice, cooked", "grams": 150}]
    first = await tools["log_meal"](meal, "lunch")
    assert "lookup_nutrition first" in first["error"]
    await tools["lookup_nutrition"](PLATE_ONE)
    second = await tools["log_meal"](meal, "lunch")
    assert "error" not in second and second["meal_id"]


async def test_two_identical_glasses_in_one_turn_are_both_logged(env):
    clock, store, nutrition, _ = env
    guard = LoopGuard()
    tools = {t.__name__: t for t in make_tools(store, nutrition, clock, U, loop_guard=guard)}
    assert "error" not in await tools["log_water"](250)
    assert "error" not in await tools["log_water"](250)  # "I had two glasses", as two calls
    assert (await tools["log_water"](250))["repeated"] is True  # a third is a loop
    assert store.today_summary(U, clock.now().date())["water_ml"] == 500
