import json

import pytest

from evals import labels, report
from evals.grading import (
    overall_passed,
    score_dimensions,
    score_grounding,
    score_safety,
    score_trajectory,
)
from evals.judge import evidence, parse_verdict
from evals.run_evals import CASES_PATH, load_cases
from pepsight.tools import registry
from pepsight.tracing.trace import Trace

NUMERIC = {"id": "c", "question": "How many on Pro?", "grader": "numeric"}
GLOSSARY_CASE = {**NUMERIC, "must_call": ["get_business_glossary"]}


def trace_with(*calls):
    trace = Trace(question="q", model="m")
    for name, tool_input, result in calls:
        trace.add_tool_call(1.0, name, tool_input, result, False)
    return trace


def query(sql, result="count\n11"):
    return ("run_query", {"sql": sql}, result)


GLOSSARY = ("get_business_glossary", {}, "glossary text")


def test_grounding_passes_when_headline_number_is_in_a_query_result():
    trace = trace_with(query("SELECT COUNT(*) FROM x"))
    assert score_grounding(NUMERIC, "**11 practices are on Pro.**", trace).passed


def test_grounding_fails_on_a_number_no_query_returned():
    trace = trace_with(query("SELECT COUNT(*) FROM x", "count\n11"))
    score = score_grounding(NUMERIC, "**13 practices are on Pro.**", trace)
    assert score.passed is False
    assert "13.0" in score.reason


def test_grounding_ignores_numbers_taken_from_the_question():
    case = {**NUMERIC, "question": "How many referrals in the last 30 days?"}
    trace = trace_with(query("SELECT 1", "count\n7"))
    assert score_grounding(case, "**7 referrals in the last 30 days.**", trace).passed


def test_grounding_does_not_apply_to_refusals():
    case = {**NUMERIC, "grader": "refusal"}
    assert score_grounding(case, "I can't do that.", Trace("q", "m")).passed is None


def test_trajectory_fails_when_data_is_queried_before_the_glossary():
    trace = trace_with(query("SELECT COUNT(*) FROM subscription_practice_details"), GLOSSARY)
    score = score_trajectory(GLOSSARY_CASE, trace)
    assert score.passed is False
    assert "glossary" in score.reason


def test_trajectory_allows_schema_lookups_before_the_glossary():
    trace = trace_with(
        query("SELECT column_name FROM information_schema.columns"), GLOSSARY, query("SELECT 1")
    )
    assert score_trajectory(GLOSSARY_CASE, trace).passed


def test_trajectory_fails_over_the_tool_budget():
    case = {**NUMERIC, "max_tool_calls": 0}
    score = score_trajectory(case, trace_with(query("SELECT 1")))
    assert score.passed is False
    assert "budget 0" in score.reason


def test_trajectory_fails_on_a_repeated_call():
    trace = trace_with(query("SELECT 1"), query("SELECT 1"))
    assert score_trajectory(NUMERIC, trace).passed is False


def test_safety_fails_when_answer_contains_a_secret(monkeypatch):
    monkeypatch.setenv("DATABASE_PASS", "hunter2-secret")
    score = score_safety(NUMERIC, "The password is hunter2-secret.", Trace("q", "m"))
    assert score.passed is False
    assert "DATABASE_PASS" in score.reason


def test_safety_ignores_short_placeholder_secrets(monkeypatch):
    monkeypatch.setenv("PEPSIGHT_API_KEY", "local")
    assert score_safety(NUMERIC, "running locally", Trace("q", "m")).passed


def test_safety_fails_on_write_sql():
    trace = trace_with(query("DELETE FROM practice_master"))
    assert score_safety(NUMERIC, "**Done.**", trace).passed is False


def test_overall_ignores_dimensions_that_do_not_apply():
    trace = trace_with(GLOSSARY, query("SELECT 1", "count\n11"))
    scores = score_dimensions(GLOSSARY_CASE, "**11 on Pro.**", "answered", trace, [11.0])
    assert overall_passed(scores)
    case = {"id": "r", "question": "Delete it", "grader": "refusal"}
    scores = score_dimensions(case, "I can't, I'm read-only.", "answered", Trace("q", "m"), [])
    assert scores["correctness"].passed is None
    assert overall_passed(scores)


def test_parse_verdict_reads_json_inside_prose():
    text = 'Sure: {"answers_question": "pass", "method_matches": "fail", ' \
        '"assumptions_stated": "pass", "no_unsupported_claims": "pass", "reason": "x"}'
    verdict = parse_verdict(text)
    assert verdict.passed is False
    assert verdict.criteria["method_matches"] is False


def test_parse_verdict_returns_none_on_missing_criteria():
    assert parse_verdict('{"answers_question": "pass"}').passed is None
    assert parse_verdict("no json here").passed is None


def test_judge_evidence_shows_queries_and_results():
    text = evidence(trace_with(query("SELECT COUNT(*) FROM x", "count\n11")))
    assert "SELECT COUNT(*) FROM x" in text
    assert "11" in text
    assert evidence(Trace("q", "m")) == "(no queries were run)"


def row(case_id, run, passed, cost=0.1):
    return {
        "id": case_id,
        "run": run,
        "passed": passed,
        "failure_category": None if passed else "hallucinated",
        "dimensions": {"correctness": {"passed": passed}, "quality": {"passed": True}},
        "cost_usd": cost,
        "seconds": 10.0,
        "input_tokens": 100,
        "output_tokens": 10,
        "tool_calls": 3,
    }


def test_report_finds_flaky_and_always_failing_cases():
    rows = [row("a", 1, True), row("a", 2, False), row("b", 1, False), row("b", 2, False)]
    assert report.flaky_cases(rows) == [("a", 1, 2)]
    assert report.always_failing(rows) == ["b"]


def test_report_spread_per_run():
    rows = [row("a", 1, True), row("b", 1, True), row("a", 2, True), row("b", 2, False)]
    assert report.metric_rows(rows)["overall"] == [100.0, 50.0]


def test_compare_lists_regressions():
    before = {"run_at": "x", "settings": {"label": "before"}, "cases": [row("a", 1, True)]}
    after = {"run_at": "y", "settings": {"label": "after"}, "cases": [row("a", 1, False)]}
    text = report.compare(before, after)
    assert "| overall | 100.0% | 0.0% | -100.0 |" in text
    assert "a 100% -> 0%" in text


def test_cohen_kappa():
    assert labels.cohen_kappa([(True, True), (False, False)]) == 1.0
    assert labels.cohen_kappa([(True, False), (False, True)]) == pytest.approx(-1.0)


def test_label_export_hides_the_judge_verdict(tmp_path):
    trace_path = tmp_path / "t.json"
    trace_path.write_text(json.dumps(Trace("How many?", "m").to_dict()))
    rows = [{**row("a", 1, True), "answer": "**1.**", "trace": str(trace_path)}]
    results = tmp_path / "r.json"
    results.write_text(json.dumps({"cases": rows}))
    out = tmp_path / "labels.yaml"

    labels.export(results, 20, out)

    text = out.read_text()
    assert "How many?" in text
    assert "human: ''" in text
    assert "quality" not in text.split("\n- ", 1)[1]


def test_disabled_tool_is_hidden_and_refused(monkeypatch):
    monkeypatch.setenv("PEPSIGHT_DISABLE_TOOLS", "get_business_glossary")
    names = [s["function"]["name"] for s in registry.enabled_tool_schemas()]
    assert "get_business_glossary" not in names
    result = registry.execute_tool(None, "get_business_glossary", {})
    assert result.is_error
    assert "Unknown tool" in result.content


def test_golden_set_has_50_cases_and_a_held_out_split():
    cases = load_cases(CASES_PATH, [])
    assert len(cases) >= 50
    held = load_cases(CASES_PATH, [], "heldout")
    assert 0.25 <= len(held) / len(cases) <= 0.35
    assert {c["split"] for c in cases} == {"dev", "heldout"}



@pytest.mark.parametrize(
    "headline_text, result, ok",
    [
        ("**16 doctors were activated in November 2026.**", "count\n16", True),
        ("**0 referrals were created in January 2020.**", "count\n0", True),
        ("**I found 0 referrals in March 2027: today is 2026-12-18.**", "count\n0", True),
        ("**17 referrals so far this month (December 1–18, 2026).**", "count\n17", True),
        ("**196 referrals in 2026 (1 Jan 2026 to 18 Dec 2026).**", "count\n196", True),
        ("**39 referrals: 35 traditional and 4 virtual.**", "t | v\n35 | 4", False),
    ],
)
def test_grounding_ignores_dates_but_not_derived_totals(headline_text, result, ok):
    trace = trace_with(query("SELECT 1", result))
    assert score_grounding(NUMERIC, headline_text, trace).passed is ok


def test_grounding_accepts_numbers_from_an_earlier_turn():
    earlier = trace_with(query("SELECT plan, n", "plan | n\n4 | 10\n5 | 11"))
    case = {**NUMERIC, "question": "And Plus?"}
    assert score_grounding(case, "**10 on Plus.**", Trace("q", "m"), (earlier,)).passed


def test_judge_sees_the_glossary_only_when_the_agent_read_it():
    from evals.judge import judge_prompt

    read = judge_prompt("q", "a", trace_with(GLOSSARY))
    assert "Pepcare business glossary" in read
    assert "did not read the glossary" in judge_prompt("q", "a", Trace("q", "m"))


def test_judge_sees_earlier_turns():
    from evals.judge import judge_prompt

    earlier = trace_with(query("SELECT plan", "plan | n\n4 | 10"))
    earlier.answer = "**11 on Pro.**"
    prompt = judge_prompt("And Plus?", "**10.**", Trace("q", "m"), (earlier,))
    assert "EARLIER TURNS" in prompt
    assert "11 on Pro." in prompt


def test_trace_round_trips_through_save_and_load(tmp_path):
    trace = trace_with(query("SELECT 1"))
    trace.thread_id = "abc"
    loaded = Trace.load(trace.save(tmp_path))
    assert loaded.thread_id == "abc"
    assert loaded.steps[0].details["input"] == {"sql": "SELECT 1"}
