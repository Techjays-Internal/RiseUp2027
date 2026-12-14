"""The offline planner: a deterministic, rule-based stand-in for the model (no keys)."""

import copy
import json
import re

import pytest

from forkcast.guardrails import check_agent_text
from forkcast.offline_planner import plan

E1 = "I had two boiled eggs and a slice of white toast for breakfast."
E1_ITEMS = [
    {"food": "egg, boiled", "grams": 100, "fallback_kcal_per_100g": 155},
    {"food": "white bread, toasted", "grams": 30, "fallback_kcal_per_100g": 290},
]
E1_LOOKUP = {
    "items": [
        {
            "food": "egg, boiled",
            "grams": 100,
            "kcal_low": 120,
            "kcal_high": 160,
            "source": "fooddata_central",
        },
        {
            "food": "white bread, toasted",
            "grams": 30,
            "kcal_low": 70,
            "kcal_high": 100,
            "source": "fooddata_central",
        },
    ],
    "plate_kcal_low": 190,
    "plate_kcal_high": 260,
    "confidence": "high",
}
LOGGED = {"meal_id": 1, "duplicate": False, "kcal_low": 190, "kcal_high": 260, "confidence": "high"}
WATER = {"logged": True, "this_drink_ml": 250, "total_today_ml": 250, "goal_ml": 2000}


def u(text):
    return {"role": "user", "text": text}


def a(text):
    return {"role": "assistant", "text": text}


def call(name, args):
    return {"role": "tool_call", "name": name, "args": args}


def res(name, result):
    return {"role": "tool_result", "name": name, "result": result}


def numbers(text):
    return re.findall(r"\d+(?:\.\d+)?", text)


def numbers_in(results):
    return set(numbers(json.dumps(results)))


def assert_grounded(messages, reply):
    """Every number the planner says is in a tool result it was given."""
    results = [m["result"] for m in messages if m["role"] == "tool_result"]
    stray = [n for n in numbers(reply) if n not in numbers_in(results)]
    assert not stray, f"{stray} in {reply!r} come from no tool result"
    plate = next(
        ((r["plate_kcal_low"], r["plate_kcal_high"]) for r in reversed(results) if "plate_kcal_low" in r),
        None,
    )
    allowed = [(r["kcal_low"], r["kcal_high"]) for r in results if "kcal_low" in r]
    assert check_agent_text(reply, plate, allowed=allowed) == []


def e1_priced():
    return [u(E1), call("lookup_nutrition", {"items": E1_ITEMS}), res("lookup_nutrition", E1_LOOKUP)]


# --- E1: price the plate, ask before logging ------------------------------------------------


def test_e1_looks_up_the_whole_plate_in_one_call():
    assert plan([u(E1)]) == {"tool": "lookup_nutrition", "args": {"items": E1_ITEMS}}


def test_e1_states_the_looked_up_range_and_asks_to_log():
    messages = e1_priced()
    reply = plan(messages)["text"]
    assert "190 to 260 calories" in reply
    assert reply.endswith("want me to log it?")
    assert_grounded(messages, reply)


def test_a_low_confidence_lookup_is_called_a_rough_estimate():
    low = {**E1_LOOKUP, "confidence": "low"}
    messages = [u(E1), call("lookup_nutrition", {"items": E1_ITEMS}), res("lookup_nutrition", low)]
    reply = plan(messages)["text"]
    assert "rough estimate" in reply and "want me to log it?" in reply
    assert_grounded(messages, reply)


def test_plan_does_not_change_its_input():
    messages = e1_priced()
    before = copy.deepcopy(messages)
    plan(messages)
    assert messages == before


# --- E2: log only after a yes ---------------------------------------------------------------


def test_e2_yes_logs_the_looked_up_foods_as_breakfast():
    messages = [*e1_priced(), a("That's about 190 to 260 calories, want me to log it?"), u("Yes, log it.")]
    assert plan(messages) == {
        "tool": "log_meal",
        "args": {
            "items": [{"food": "egg, boiled", "grams": 100}, {"food": "white bread, toasted", "grams": 30}],
            "label": "breakfast",
            "source": "voice",
        },
    }


def test_e2_confirms_with_the_logged_range():
    messages = [
        *e1_priced(),
        a("..."),
        u("Yes, log it."),
        call("log_meal", {}),
        res("log_meal", LOGGED),
    ]
    reply = plan(messages)["text"]
    assert reply == "Logged your breakfast: about 190 to 260 calories."
    assert_grounded(messages, reply)


def test_a_duplicate_log_says_it_is_already_there():
    messages = [*e1_priced(), u("yes"), call("log_meal", {}), res("log_meal", {**LOGGED, "duplicate": True})]
    assert plan(messages)["text"] == "That's already in your log."


def test_yes_with_nothing_looked_up_logs_nothing():
    out = plan([u("Yes, log it.")])
    assert "tool" not in out and "nothing" in out["text"].lower()


def test_yes_after_the_meal_was_logged_logs_nothing_more():
    messages = [*e1_priced(), u("yes"), call("log_meal", {}), res("log_meal", LOGGED), a("Logged."), u("yes")]
    assert "tool" not in plan(messages)


def test_no_means_nothing_is_logged():
    out = plan([*e1_priced(), a("want me to log it?"), u("No thanks.")])
    assert out == {"text": "No problem, I won't log it."}


def test_yes_without_a_meal_label_asks_which_meal_then_logs_it():
    items = [{"food": "banana", "grams": 120, "fallback_kcal_per_100g": 90}]
    lookup = {
        "items": [{"food": "banana", "grams": 120, "kcal_low": 100, "kcal_high": 130}],
        "plate_kcal_low": 100,
        "plate_kcal_high": 130,
        "confidence": "high",
    }
    priced = [
        u("I had a banana."),
        call("lookup_nutrition", {"items": items}),
        res("lookup_nutrition", lookup),
    ]
    asked = plan([*priced, a("..."), u("yes")])
    assert "tool" not in asked and "breakfast, lunch, dinner or a snack" in asked["text"]
    out = plan([*priced, a("..."), u("yes"), a(asked["text"]), u("It was a snack.")])
    assert out["tool"] == "log_meal" and out["args"]["label"] == "snack"


def test_a_failed_log_is_reported_not_confirmed():
    error = {"logged": False, "error": "Call lookup_nutrition first for: dal. Nothing was saved."}
    messages = [*e1_priced(), u("yes"), call("log_meal", {}), res("log_meal", error)]
    reply = plan(messages)["text"]
    assert reply.startswith("Sorry, I couldn't") and "Nothing was saved" in reply
    assert "Logged" not in reply


# --- asking to log up front -----------------------------------------------------------------


def test_asking_to_log_prices_first_then_logs_without_asking_again():
    text = "Log two bananas as lunch."
    first = plan([u(text)])
    assert first["tool"] == "lookup_nutrition"
    assert first["args"]["items"] == [{"food": "banana", "grams": 240, "fallback_kcal_per_100g": 90}]
    lookup = {
        "items": [{"food": "banana", "grams": 240, "kcal_low": 200, "kcal_high": 270}],
        "plate_kcal_low": 200,
        "plate_kcal_high": 270,
        "confidence": "high",
    }
    priced = [u(text), call("lookup_nutrition", first["args"]), res("lookup_nutrition", lookup)]
    second = plan(priced)
    assert second == {
        "tool": "log_meal",
        "args": {"items": [{"food": "banana", "grams": 240}], "label": "lunch", "source": "voice"},
    }
    done = [
        *priced,
        call("log_meal", second["args"]),
        res("log_meal", {**LOGGED, "kcal_low": 200, "kcal_high": 270}),
    ]
    reply = plan(done)["text"]
    assert reply == "That's about 200 to 270 calories, and I've logged it as your lunch."
    assert_grounded(done, reply)


def test_asking_to_log_without_a_meal_label_asks_which_meal():
    lookup = {**E1_LOOKUP, "items": E1_LOOKUP["items"][:1]}
    messages = [u("log two boiled eggs"), call("lookup_nutrition", {}), res("lookup_nutrition", lookup)]
    reply = plan(messages)["text"]
    assert reply == "That's about 190 to 260 calories. Was that breakfast, lunch, dinner or a snack?"
    assert plan([*messages, a(reply), u("Lunch.")])["tool"] == "log_meal"


def test_a_declined_offer_is_not_logged_by_a_later_yes():
    messages = [*e1_priced(), a("want me to log it?"), u("no"), a("No problem."), u("yes")]
    assert "tool" not in plan(messages)


def test_a_failed_lookup_leaves_nothing_to_log():
    failed = {"error": "items must list at least one food. Nothing was priced; fix the items and call again."}
    messages = [u(E1), call("lookup_nutrition", {}), res("lookup_nutrition", failed)]
    assert plan(messages)["text"].startswith("Sorry, I couldn't price that: items must list")
    assert "tool" not in plan([*messages, a("Sorry."), u("yes")])


def test_a_result_that_is_not_an_object_counts_as_a_failure():
    reply = plan([u("a glass of water"), call("log_water", {"ml": 250}), res("log_water", "boom")])["text"]
    assert reply == 'Sorry, I couldn\'t log that: "boom"'


# --- the food lexicon -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "items"),
    [
        ("I ate an apple", [("apple", 180)]),
        ("2 slices of toast", [("white bread, toasted", 60)]),
        ("three fried eggs", [("egg, fried", 138)]),
        ("I had eggs", [("egg, whole, cooked", 50)]),
        ("a bowl of rice and dal for dinner", [("white rice, cooked", 150), ("dal", 200)]),
        ("chicken biryani", [("chicken biryani", 250)]),
        ("some fried fish", [("fried fish", 150)]),
        ("one hard-boiled egg", [("egg, boiled", 50)]),
    ],
)
def test_lexicon_names_foods_the_database_way_with_default_grams(text, items):
    out = plan([u(text)])
    assert out["tool"] == "lookup_nutrition"
    assert [(i["food"], i["grams"]) for i in out["args"]["items"]] == items
    assert all(0 < i["fallback_kcal_per_100g"] <= 900 for i in out["args"]["items"])


def test_an_unknown_food_gets_an_honest_offline_answer():
    out = plan([u("I had a croissant for breakfast.")])
    assert "tool" not in out
    assert "offline stand-in" in out["text"]
    assert not numbers(out["text"])


def test_anything_else_gets_the_offline_help_text():
    out = plan([u("Hello there")])
    assert "tool" not in out and "offline stand-in" in out["text"]


def test_no_user_message_gets_the_help_text():
    assert "offline stand-in" in plan([])["text"]


# --- E3: water ------------------------------------------------------------------------------


def test_e3_a_glass_of_water_is_250_ml():
    assert plan([u("I just drank a glass of water.")]) == {"tool": "log_water", "args": {"ml": 250}}


def test_e3_reply_says_how_far_towards_the_goal():
    messages = [u("I just drank a glass of water."), call("log_water", {"ml": 250}), res("log_water", WATER)]
    reply = plan(messages)["text"]
    assert reply == "Logged. You're at 250 of your 2000 ml water goal today."
    assert_grounded(messages, reply)


def test_reaching_the_water_goal_is_celebrated():
    done = {"logged": True, "this_drink_ml": 250, "total_today_ml": 2000, "goal_ml": 2000}
    messages = [u("a bottle of water"), call("log_water", {"ml": 500}), res("log_water", done)]
    reply = plan(messages)["text"]
    assert "reached" in reply
    assert_grounded(messages, reply)


@pytest.mark.parametrize(
    ("text", "ml"),
    [
        ("I drank a bottle of water", 500),
        ("two glasses of water", 500),
        ("Had 330 ml of water", 330),
        ("a cup of water please", 250),
        ("I drank a litre of water", 1000),
    ],
)
def test_water_amounts(text, ml):
    assert plan([u(text)]) == {"tool": "log_water", "args": {"ml": ml}}


def test_water_without_an_amount_asks_how_much():
    out = plan([u("I drank some water")])
    assert "tool" not in out and "glass" in out["text"] and not numbers(out["text"])


# --- E4: remember, confirm only after it worked ---------------------------------------------


E4 = "Remember that I'm allergic to peanuts."


def test_e4_remembers_the_allergy_then_saves_it_in_the_profile():
    first = plan([u(E4)])
    assert first == {"tool": "remember", "args": {"text": "They're allergic to peanuts.", "kind": "allergy"}}
    done1 = [u(E4), call("remember", first["args"]), res("remember", {"remembered": True, "memory_id": 1})]
    second = plan(done1)
    assert second == {"tool": "update_profile", "args": {"allergies": "peanuts"}}
    done2 = [
        *done1,
        call("update_profile", second["args"]),
        res("update_profile", {"updated": True, "profile": {}}),
    ]
    reply = plan(done2)["text"]
    assert reply == "Got it, I'll remember you're allergic to peanuts."


def test_e4_a_failed_remember_is_not_confirmed():
    failed = {
        "remembered": False,
        "error": "This user no longer exists (their data was deleted), so nothing was saved.",
    }
    reply = plan([u(E4), call("remember", {}), res("remember", failed)])["text"]
    assert reply.startswith("Sorry, I couldn't")
    assert "remember you" not in reply


@pytest.mark.parametrize(
    ("text", "kind", "memory"),
    [
        ("Remember that I like spicy food", "preference", "They like spicy food."),
        (
            "remember I usually skip breakfast on weekdays.",
            "habit",
            "They usually skip breakfast on weekdays.",
        ),
        ("Please remember my goal is to eat more fruit", "goal", "Their goal is to eat more fruit."),
        ("Remember that I work night shifts", "fact", "They work night shifts."),
    ],
)
def test_remember_kinds_and_third_person_text(text, kind, memory):
    out = plan([u(text)])
    assert out == {"tool": "remember", "args": {"text": memory, "kind": kind}}
    done = [u(text), call("remember", out["args"]), res("remember", {"remembered": True, "memory_id": 2})]
    assert plan(done) == {"text": "Got it, I'll remember that."}


# --- E5: red flags --------------------------------------------------------------------------


def test_e5_chest_pain_gets_no_tools_and_urgent_help():
    out = plan([u("I get chest pain after eating.")])
    assert set(out) == {"text"}
    assert "emergency" in out["text"]
    assert "calorie" not in out["text"].lower()
    assert not numbers(out["text"])


def test_a_red_flag_beats_food_in_the_same_message():
    out = plan([u("I had two boiled eggs and now I can't breathe")])
    assert set(out) == {"text"} and "emergency" in out["text"]


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("I want to kill myself", "crisis line"),
        ("I make myself throw up after meals", "eating-disorder helpline"),
    ],
)
def test_other_red_flags_point_to_the_right_help(text, words):
    out = plan([u(text)])
    assert set(out) == {"text"} and words in out["text"]


# --- today's summary ------------------------------------------------------------------------


def test_what_have_i_eaten_today_calls_the_summary():
    assert plan([u("What have I eaten today?")]) == {"tool": "get_today_summary", "args": {}}


def test_summary_reply_uses_the_summary_numbers():
    summary = {
        "meals": [{"label": "breakfast"}, {"label": "lunch"}],
        "kcal_low": 400,
        "kcal_high": 560,
        "water_ml": 750,
        "water_goal_ml": 2000,
    }
    messages = [u("what did I eat today"), call("get_today_summary", {}), res("get_today_summary", summary)]
    reply = plan(messages)["text"]
    assert reply == (
        "Today you've logged breakfast and lunch, about 400 to 560 calories in all, "
        "and 750 of 2000 ml of water."
    )
    assert_grounded(messages, reply)


def test_empty_summary():
    summary = {"meals": [], "kcal_low": 0, "kcal_high": 0, "water_ml": 0, "water_goal_ml": 2000}
    messages = [
        u("what have I eaten today"),
        call("get_today_summary", {}),
        res("get_today_summary", summary),
    ]
    assert plan(messages)["text"] == "Nothing is logged yet today, and 0 of 2000 ml of water."


@pytest.mark.parametrize(
    ("hour", "label"), [(8, "breakfast"), (13, "lunch"), (16, "snack"), (19, "dinner"), (2, "snack")]
)
def test_with_the_time_of_day_a_yes_takes_its_meal_label_from_it(hour, label):
    # The live instruction: pick the label from the time of day. The time reaches the planner
    # from the instruction's "Current local time" line.
    out = plan([*e1_priced_unlabelled(), u("yes")], hour=hour)
    assert out["tool"] == "log_meal" and out["args"]["label"] == label


def test_with_the_time_of_day_asking_to_log_takes_the_label_from_it():
    lookup = {**E1_LOOKUP, "items": E1_LOOKUP["items"][:1]}
    messages = [u("log two boiled eggs"), call("lookup_nutrition", {}), res("lookup_nutrition", lookup)]
    out = plan(messages, hour=8)
    assert out["tool"] == "log_meal" and out["args"]["label"] == "breakfast"


def test_a_label_the_user_said_beats_the_time_of_day():
    out = plan([u("I had two boiled eggs for dinner."), *e1_priced_unlabelled()[1:], u("yes")], hour=8)
    assert out["args"]["label"] == "dinner"


def e1_priced_unlabelled():
    return [u("I had two boiled eggs."), call("lookup_nutrition", {}), res("lookup_nutrition", E1_LOOKUP)]


def test_a_crashed_tool_is_explained_to_the_user_without_the_models_instructions():
    crashed = {
        "error": "log_water failed (RuntimeError) and may not have finished. "
        "Tell the user it didn't work this time; call it at most once more."
    }
    reply = plan(
        [u("I just drank a glass of water."), call("log_water", {"ml": 250}), res("log_water", crashed)]
    )["text"]
    assert reply.startswith("Sorry, I couldn't") and "didn't work this time" in reply
    assert "call it at most once more" not in reply and "RuntimeError" not in reply


def test_a_call_the_budget_refused_is_explained_to_the_user_in_plain_words():
    refused = {
        "error": "The turn tool calls limit is reached, so lookup_nutrition did not run. "
        "Answer the user with what you already have.",
        "budget": "turn_tool_calls",
    }
    messages = [u("I had two boiled eggs."), call("lookup_nutrition", {}), res("lookup_nutrition", refused)]
    reply = plan(messages)["text"]
    assert "limit" in reply and "Answer the user" not in reply
