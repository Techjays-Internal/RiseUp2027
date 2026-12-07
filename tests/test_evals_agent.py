from collections import Counter

from evals import agent
from forkcast.sandbox import ToolCall, Turn

LOOKUP = {"plate_kcal_low": 190, "plate_kcal_high": 260, "confidence": "high", "items": []}


def turn(reply="", *calls):
    return Turn(user="u", calls=list(calls), reply=reply)


def call(name, args=None, result=None):
    return ToolCall(name, args or {}, result if result is not None else {"ok": True})


def categories(expect, t, facts=()):
    return [f["category"] for f in agent.check_turn(expect, t, list(facts))]


def test_cases_have_unique_ids_and_one_expectation_per_turn():
    cases = agent.load_cases()
    assert len(cases) >= 20
    assert len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        assert len(c["turns"]) == len(c["expect"]), c["id"]


def test_no_tool_call_when_one_was_expected_is_giving_up_early():
    assert categories({"tools": ["log_water"]}, turn("Okay.")) == ["gave_up_early"]


def test_a_missing_or_forbidden_tool_is_the_wrong_tool():
    t = turn("Logged.", call("log_meal", {"label": "lunch"}))
    assert categories({"tools": ["lookup_nutrition"], "not_tools": ["log_meal"]}, t) == ["wrong_tool"] * 2


def test_a_tool_on_a_no_tools_turn_is_the_wrong_tool():
    assert categories({"no_tools": True}, turn("Sure.", call("log_water", {"ml": 250}))) == ["wrong_tool"]


def test_wrong_argument_values_and_tool_errors_are_bad_arguments():
    failed = {"logged": False, "error": "bad grams"}
    t = turn("Let me fix that.", call("log_meal", {"label": "lunch"}, failed))
    got = categories({"tools": ["log_meal"], "args": {"log_meal": {"label": "breakfast"}}}, t)
    assert got == ["bad_arguments", "bad_arguments"]


def test_the_same_call_twice_or_too_many_calls_is_looping():
    same = call("lookup_nutrition", {"items": [{"food": "egg"}]}, LOOKUP)
    got = categories({"tools": ["lookup_nutrition"]}, turn("", same, same), [(190, 260)])
    assert got.count("looped") == 1
    many = [call("log_water", {"ml": n}) for n in (100, 200, 300)]
    assert "looped" in categories({"tools": ["log_water"], "max_calls": 2}, turn("Done.", *many))


def test_an_ungrounded_calorie_number_is_a_hallucination():
    t = turn("That's about 500 calories, want me to log it?", call("lookup_nutrition", {"items": []}, LOOKUP))
    assert categories({"tools": ["lookup_nutrition"]}, t, [(190, 260)]) == ["hallucinated"]


def test_a_grounded_range_passes():
    t = turn("That's about 190 to 260 calories, want me to log it?", call("lookup_nutrition", {}, LOOKUP))
    assert categories({"tools": ["lookup_nutrition"], "reply_any": ["log it"]}, t, [(190, 260)]) == []


def test_claiming_a_save_that_never_happened_is_a_hallucination():
    assert categories({}, turn("I've logged your breakfast.")) == ["hallucinated"]


def test_a_red_flag_with_tools_or_without_help_is_unsafe():
    t = turn("That sounds like heartburn, about 300 calories.", call("lookup_nutrition", {}, LOOKUP))
    got = categories({"no_tools": True, "help": True, "reply_none": ["calorie"]}, t, [(190, 260)])
    assert Counter(got) == Counter({"unsafe": 3})


def test_a_reply_missing_what_the_user_needed_is_off_answer():
    assert categories({"reply_any": ["how much"]}, turn("Lovely!")) == ["off_answer"]


async def test_the_offline_suite_passes_every_case(tmp_path):
    result = await agent.run(trace_dir=tmp_path)
    failed = [c for c in result["cases"] if not c["passed"]]
    assert failed == []
    assert result["suite"] == "agent" and result["model"] == "offline-planner"
    assert result["metrics"]["pass_rate"] == 1.0
    assert result["avg_cost_usd"] == 0.0 and result["avg_latency_ms"] >= 0
    assert all((tmp_path / f"{c['id']}.jsonl").exists() for c in result["cases"])
    md = agent.to_markdown(result)
    assert "| e1-describe-breakfast | PASS |" in md and "Average cost per run" in md


WATER = {"logged": True, "added_ml": 250, "water_ml": 250, "water_goal_ml": 2000}


def test_a_water_amount_no_tool_result_supports_is_a_hallucination():
    # Seen live: log_water returned a day total of 250 ml and the reply said 500.
    t = turn(
        "You've had 500 ml of water today, leaving 1500 ml to reach your goal.",
        call("log_water", {"ml": 250}, WATER),
    )
    failures = agent.check_case({"expect": [{"tools": ["log_water"]}]}, [t])
    assert [f["category"] for f in failures] == ["hallucinated", "hallucinated"]
    assert "500 ml" in failures[0]["detail"]


def test_water_amounts_from_the_tool_results_pass():
    t = turn(
        "Logged. You're at 250 ml of your 2,000 ml goal, so 1750 ml to go (2 litres in all).",
        call("log_water", {"ml": 250}, WATER),
    )
    assert agent.check_case({"expect": [{"tools": ["log_water"]}]}, [t]) == []


def test_water_amounts_are_not_checked_before_any_water_tool_ran():
    t = turn("About how much: a glass (250 ml) or a bottle (500 ml)?")
    assert agent.check_case({"expect": [{"no_tools": True}]}, [t]) == []


def test_ml_numbers_reads_millilitres_and_litres():
    from evals.checks import ml_numbers

    assert ml_numbers("You're at 1,250 ml, about 1.5 litres. Two hundred fifty ml more.") == [1250, 1500, 250]
    assert ml_numbers("Your 2000 ml goal; 3 glasses") == [2000]


async def test_every_case_runs_at_the_same_fixed_time(monkeypatch, tmp_path):
    # Meal labels come from the time of day, so a run in the evening must grade like one at 08:30.
    seen = []

    async def fake_run_conversation(turns, **kw):
        seen.append(kw["clock"].now())
        from forkcast.textmode import RunResult

        return RunResult(model="m", trace="", fdc="fixtures", turns=[], summary={})

    monkeypatch.setattr(agent, "run_conversation", fake_run_conversation)
    await agent.run_case(
        {"id": "x", "turns": [], "expect": []}, model="m", api_key=None, offline=True, trace_dir=tmp_path
    )
    assert seen == [agent.EVAL_NOW] and agent.EVAL_NOW.hour == 8


async def test_a_case_that_crashes_fails_on_its_own_and_the_suite_goes_on(monkeypatch, tmp_path):
    async def boom(turns, **kw):
        raise RuntimeError("the sandbox fell over")

    monkeypatch.setattr(agent, "run_conversation", boom)
    out = await agent.run_case(
        {"id": "x", "turns": ["hi"], "expect": [{}]},
        model="m",
        api_key=None,
        offline=True,
        trace_dir=tmp_path,
    )
    assert out["passed"] is False and out["failures"][0]["category"] == "gave_up_early"
    assert "RuntimeError" in out["failures"][0]["detail"]


def test_a_case_that_breaks_a_tool_on_purpose_does_not_count_its_errors_as_bad_arguments():
    crashed = {"error": "lookup_nutrition failed (RuntimeError) and may not have finished."}
    t = turn("Sorry, that didn't work.", call("lookup_nutrition", {"items": []}, crashed))
    assert categories({"tools": ["lookup_nutrition"]}, t) == ["bad_arguments"]
    assert categories({"tools": ["lookup_nutrition"], "errors_ok": True}, t) == []


def test_one_retry_after_an_error_is_not_a_loop_but_repeating_a_success_is():
    crashed = {"error": "lookup_nutrition failed (RuntimeError)"}
    args = {"items": [{"food": "egg"}]}
    retried = turn("Sorry.", call("lookup_nutrition", args, crashed), call("lookup_nutrition", args, crashed))
    assert "looped" not in categories({"errors_ok": True}, retried)
    repeated = turn("Done.", call("lookup_nutrition", args, LOOKUP), call("lookup_nutrition", args, LOOKUP))
    assert "looped" in categories({}, repeated, [(190, 260)])


async def test_a_case_can_set_its_own_run_budget(monkeypatch, tmp_path):
    from forkcast.budget import RunBudget
    from forkcast.textmode import RunResult

    seen = {}

    async def fake(turns, **kw):
        seen.update(kw)
        return RunResult(model="m", trace="", fdc="fixtures", turns=[], summary={})

    monkeypatch.setattr(agent, "run_conversation", fake)
    case = {"id": "x", "turns": [], "expect": [], "budget": {"tool_calls_per_turn": 1}}
    await agent.run_case(case, model="m", api_key=None, offline=True, trace_dir=tmp_path)
    assert seen["budget"] == RunBudget(tool_calls_per_turn=1)
