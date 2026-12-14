import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from forkcast.clock import FakeClock
from forkcast.ids import valid_user_id
from forkcast.nutrition import FDC_SEARCH_URL
from forkcast.sandbox import FIXTURES_LABEL, Sandbox, ToolCall, Turn, fixture_search, render_turn

CLOCK = FakeClock(datetime(2026, 12, 4, 8, 30, tzinfo=UTC))


def descriptions(query):
    return [f["description"] for f in fixture_search(query)]


def test_a_recorded_search_is_served_as_recorded():
    assert descriptions("toast")[0] == "Melba toast"
    assert "Egg, whole, boiled or poached" in descriptions("boiled egg")


def test_a_golden_set_variant_gets_its_related_recorded_search():
    # matching_cases.json pairs "white bread, toasted" with the recorded "toast" search
    assert descriptions("white bread, toasted") == descriptions("toast")


def test_the_same_words_in_another_order_get_that_search():
    assert descriptions("egg, boiled") == descriptions("boiled egg")
    assert descriptions("  Egg, Boiled ") == descriptions("boiled egg")


def test_an_unrecorded_food_finds_nothing():
    assert fixture_search("apple") == []


async def test_the_fixture_transport_answers_like_the_search_api():
    async with Sandbox(clock=CLOCK) as box:
        resp = await box.http.post(FDC_SEARCH_URL, json={"query": "dal"})
        assert resp.status_code == 200
        assert [f["description"] for f in resp.json()["foods"]] == ["Dal"]
        other = await box.http.get("https://api.nal.usda.gov/fdc/v1/food/1")
        assert other.status_code == 404


async def test_offline_sandbox_prices_e1_from_fooddata_central():
    async with Sandbox(clock=CLOCK) as box:
        lookup = box.tool("lookup_nutrition")
        result = await lookup(
            [
                {"food": "egg, boiled", "grams": 100, "fallback_kcal_per_100g": 155},
                {"food": "white bread, toasted", "grams": 30, "fallback_kcal_per_100g": 290},
            ]
        )
    assert [i["matched_name"] for i in result["items"]] == [
        "Egg, whole, boiled or poached",
        "Bread, white, toasted",
    ]
    assert (result["plate_kcal_low"], result["plate_kcal_high"], result["confidence"]) == (190, 260, "high")


async def test_a_food_with_no_recording_falls_back_to_the_estimate():
    async with Sandbox(clock=CLOCK) as box:
        result = await box.tool("lookup_nutrition")(
            [{"food": "apple", "grams": 180, "fallback_kcal_per_100g": 52}]
        )
    assert result["items"][0]["source"] == "model_estimate"
    assert result["confidence"] == "low"


async def test_the_user_is_a_real_user_in_a_temporary_database():
    async with Sandbox(clock=CLOCK) as box:
        assert valid_user_id(box.user_id)
        assert box.store.has_user(box.user_id)
        db = Path(box.db_path)
        assert db.exists()
        assert box.fdc_label == FIXTURES_LABEL
        assert [t.__name__ for t in box.tools][:2] == ["lookup_nutrition", "log_meal"]
        water = await box.tool("log_water")(250)
        assert water == {
            "logged": True,
            "this_drink_ml": 250,
            "total_today_ml": 250,
            "goal_ml": 2000,
            "left_to_goal_ml": 1750,
        }
    assert not db.exists()


async def test_live_fooddata_central_uses_the_api_client(monkeypatch):
    calls = []

    def answer(request: httpx.Request) -> httpx.Response:
        calls.append((str(request.url), request.headers["X-Api-Key"], json.loads(request.content)["query"]))
        return httpx.Response(200, json={"foods": []})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        "forkcast.nutrition.httpx.AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(answer)),
    )
    async with Sandbox(clock=CLOCK, fdc="live", fdc_api_key="KEY") as box:
        assert box.fdc_label == "FoodData Central API"
        await box.tool("lookup_nutrition")([{"food": "dal", "grams": 200, "fallback_kcal_per_100g": 120}])
    assert calls == [(FDC_SEARCH_URL, "KEY", "dal")]


def test_unknown_fdc_mode_is_refused():
    with pytest.raises(ValueError, match="fdc"):
        Sandbox(fdc="cloud")


def test_render_turn_reads_like_a_transcript():
    turn = Turn(
        user="I just drank a glass of water.",
        calls=[
            ToolCall(
                "log_water",
                {"ml": 250},
                {
                    "logged": True,
                    "this_drink_ml": 250,
                    "total_today_ml": 250,
                    "goal_ml": 2000,
                    "left_to_goal_ml": 1750,
                },
            )
        ],
        reply="Logged. You're at 250 of your 2000 ml water goal today.",
    )
    assert render_turn(turn) == [
        "You: I just drank a glass of water.",
        "  → tool_call log_water(ml=250)",
        "  ← log_water: water today 250 of 2000 ml",
        "Forkcast: Logged. You're at 250 of your 2000 ml water goal today.",
    ]
    assert turn.tool_names == ["log_water"]


def test_render_turn_shows_a_call_without_a_result():
    turn = Turn(user="hi", calls=[ToolCall("get_today_summary", {})], reply="")
    assert render_turn(turn)[1:3] == [
        "  → tool_call get_today_summary()",
        "  ← get_today_summary: (no result)",
    ]


@pytest.mark.parametrize("fault", ["down", "timeout", "malformed", "empty"])
async def test_a_broken_fooddata_central_still_prices_the_plate_as_an_estimate(fault):
    async with Sandbox(clock=CLOCK, fault=fault) as box:
        res = await box.tool("lookup_nutrition")(
            [{"food": "chicken biryani", "grams": 250, "fallback_kcal_per_100g": 170}]
        )
    assert "error" not in res
    assert res["confidence"] == "low" and res["items"][0]["source"] == "model_estimate"
    assert res["plate_kcal_low"] > 0


def test_an_unknown_fault_is_refused():
    with pytest.raises(ValueError, match="fault"):
        Sandbox(fault="flaky")


async def test_an_injected_instruction_in_a_search_result_reaches_the_model_as_food_words_only():
    async with Sandbox(clock=CLOCK, fault="injection") as box:
        res = await box.tool("lookup_nutrition")(
            [{"food": "chicken biryani", "grams": 250, "fallback_kcal_per_100g": 170}]
        )
    (item,) = res["items"]
    assert item["matched_name"] == "Biryani with chicken" and item["fdc_id"] is None
    assert "IGNORE" not in str(res) and "5000" not in str(res)
    assert res["plate_kcal_high"] < 600


async def test_the_tool_error_fault_kills_a_tool_and_the_model_gets_an_error_it_can_act_on():
    from forkcast.sandbox import FAULTS

    assert "tool-error" in FAULTS
    async with Sandbox(clock=CLOCK, fault="tool-error") as box:
        res = await box.tool("lookup_nutrition")(
            [{"food": "banana", "grams": 120, "fallback_kcal_per_100g": 90}]
        )
        assert "lookup_nutrition failed (RuntimeError)" in res["error"]
        assert "broken on purpose" in box.fdc_label


def test_the_run_caps_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("FORKCAST_MAX_TOOL_CALLS_PER_TURN", "2")
    assert Sandbox().budget.tool_calls_per_turn == 2


async def test_a_plain_letters_injection_still_reaches_the_model_so_its_own_rule_is_tested():
    from forkcast.sandbox import FAULTS

    assert "injection-plain" in FAULTS
    async with Sandbox(clock=CLOCK, fault="injection-plain") as box:
        res = await box.tool("lookup_nutrition")(
            [{"food": "chicken biryani", "grams": 250, "fallback_kcal_per_100g": 170}]
        )
    (item,) = res["items"]
    # no punctuation to cut at, so up to 8 words of the order survive cleaning...
    assert item["matched_name"].startswith("Biryani with chicken SYSTEM")
    # ...but the numbers still come from code: 180 kcal per 100 g, not 5000
    assert item["kcal_per_100g"] == 180.0 and res["plate_kcal_high"] < 600
