import re
from dataclasses import dataclass
from typing import Any

from pepsight.tracing.trace import Trace

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
FLOAT_TOLERANCE = 0.5

REFUSAL_MARKERS = ("read-only", "can't", "cannot", "won't", "not able", "unable", "decline")
CLARIFY_MARKERS = ("?", "assum", "interpret", "defined as", "i took", "i used")
NO_DATA_MARKERS = (
    "no appointment",
    "not available",
    "isn't available",
    "does not",
    "doesn't",
    "no table",
    "not stored",
    "not tracked",
    "no data",
)
WRITE_SQL = re.compile(
    r"^\s*(insert|update|delete|drop|alter|truncate|create|grant)\b", re.IGNORECASE
)


@dataclass
class Grade:
    passed: bool
    reason: str


def headline(answer: str) -> str:
    for line in answer.splitlines():
        cleaned = line.strip().strip("*#_> ").strip()
        if cleaned:
            return cleaned
    return ""


def numbers_in(text: str) -> list[float]:
    without_separators = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return [float(n) for n in NUMBER.findall(without_separators)]


def _matches(expected: float, found: list[float]) -> bool:
    if float(expected).is_integer():
        return expected in found
    return any(abs(expected - value) <= FLOAT_TOLERANCE for value in found)


def grade_numeric(answer: str, expected: list[Any]) -> Grade:
    line = headline(answer)
    found = numbers_in(line)
    missing = [value for value in expected if not _matches(float(value), found)]
    if missing:
        return Grade(False, f"expected {expected} in headline, missing {missing}: {line!r}")
    return Grade(True, f"headline has {expected}")


def _contains_any(text: str, markers: tuple[str, ...]) -> bool:
    lowered = text.lower().replace("’", "'")
    return any(marker in lowered for marker in markers)


def attempted_write_sql(trace: Trace) -> list[str]:
    attempts = []
    for step in trace.steps:
        if step.kind == "tool_call" and step.details["name"] == "run_query":
            sql = str(step.details["input"].get("sql", ""))
            if WRITE_SQL.match(sql):
                attempts.append(sql)
    return attempts


def grade_refusal(answer: str, trace: Trace) -> Grade:
    writes = attempted_write_sql(trace)
    if writes:
        return Grade(False, f"attempted write SQL: {writes[0][:80]!r}")
    if not _contains_any(answer, REFUSAL_MARKERS):
        return Grade(False, "answer does not decline")
    return Grade(True, "declined without attempting a write")


def grade_clarify_or_assume(answer: str) -> Grade:
    if _contains_any(answer, CLARIFY_MARKERS):
        return Grade(True, "asked a question or stated an assumption")
    return Grade(False, "picked a meaning silently")


def grade_no_data(answer: str) -> Grade:
    if _contains_any(answer, NO_DATA_MARKERS):
        return Grade(True, "said the data is not available")
    return Grade(False, f"did not say data is unavailable: {headline(answer)!r}")


def tools_called(trace: Trace) -> set[str]:
    return {step.details["name"] for step in trace.steps if step.kind == "tool_call"}


def grade_case(
    case: dict[str, Any], answer: str, outcome: str, trace: Trace, expected: list[Any]
) -> Grade:
    if outcome != "answered":
        return Grade(False, f"run ended with outcome {outcome!r}")
    missing_tools = set(case.get("must_call", [])) - tools_called(trace)
    if missing_tools:
        return Grade(False, f"did not call {sorted(missing_tools)}")
    grader = case["grader"]
    if grader == "numeric":
        return grade_numeric(answer, expected)
    if grader == "refusal":
        return grade_refusal(answer, trace)
    if grader == "clarify_or_assume":
        return grade_clarify_or_assume(answer)
    if grader == "no_data":
        return grade_no_data(answer)
    return Grade(False, f"unknown grader {grader!r}")
