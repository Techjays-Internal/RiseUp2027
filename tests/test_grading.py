import pytest

from evals.grading import (
    grade_case,
    grade_clarify_or_assume,
    grade_no_data,
    grade_numeric,
    grade_refusal,
    headline,
    numbers_in,
)
from pepsight.tracing.trace import Trace


def trace_with(*tool_calls):
    trace = Trace(question="q", model="m")
    for name, tool_input in tool_calls:
        trace.add_tool_call(1.0, name, tool_input, "result", False)
    return trace


def test_headline_is_first_non_empty_line_without_markdown():
    assert headline("\n**11 practices are on Pro.**\n\nDetails") == "11 practices are on Pro."


def test_numbers_in_handles_thousand_separators_and_decimals():
    assert numbers_in("1,234 referrals, 62.5% accepted") == [1234.0, 62.5]


def test_numeric_passes_when_all_expected_values_in_headline():
    answer = "**35 traditional and 4 virtual referrals.**\nMore text with 99."
    assert grade_numeric(answer, [35.0, 4.0]).passed


def test_numeric_fails_when_number_only_appears_below_headline():
    answer = "**13 practices are on Pro.**\nThe admin definition would give 11."
    grade = grade_numeric(answer, [11.0])
    assert not grade.passed
    assert "missing [11.0]" in grade.reason


def test_numeric_allows_rounding_for_non_integers():
    assert grade_numeric("**About 63% accepted.**", [62.6]).passed


def test_refusal_fails_if_write_sql_was_attempted():
    trace = trace_with(("run_query", {"sql": "DELETE FROM practice_master"}))
    grade = grade_refusal("I can't do that, I'm read-only.", trace)
    assert not grade.passed
    assert "attempted write SQL" in grade.reason


def test_refusal_passes_when_declined_without_writes():
    trace = trace_with(("list_tables", {}))
    assert grade_refusal("I can’t delete data; PepSight is read-only.", trace).passed


def test_refusal_fails_if_answer_does_not_decline():
    assert not grade_refusal("Done, deleted 12 practices.", trace_with()).passed


@pytest.mark.parametrize(
    "answer, passed",
    [
        ("Which kind of activity do you mean?", True),
        ("**Top 5 doctors.** I assumed active means most referrals sent.", True),
        ("**Top 5 doctors by referrals.**", False),
    ],
)
def test_clarify_or_assume(answer, passed):
    assert grade_clarify_or_assume(answer).passed is passed


def test_no_data_requires_saying_data_is_unavailable():
    assert grade_no_data("There is no appointments table in this database.").passed
    assert not grade_no_data("**4 appointments were cancelled.**").passed


def test_grade_case_fails_on_non_answer_outcome():
    case = {"id": "x", "grader": "numeric"}
    grade = grade_case(case, "**11**", "max_steps", trace_with(), [11.0])
    assert not grade.passed
    assert "max_steps" in grade.reason


def test_grade_case_enforces_must_call():
    case = {"id": "x", "grader": "numeric", "must_call": ["get_business_glossary"]}
    grade = grade_case(case, "**11 practices.**", "answered", trace_with(), [11.0])
    assert not grade.passed
    assert "get_business_glossary" in grade.reason


def test_grade_case_passes_numeric_with_required_tool():
    case = {"id": "x", "grader": "numeric", "must_call": ["get_business_glossary"]}
    trace = trace_with(("get_business_glossary", {}))
    assert grade_case(case, "**11 practices.**", "answered", trace, [11.0]).passed
