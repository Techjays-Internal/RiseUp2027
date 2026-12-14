"""Parse and check the model's final answer, then apply the guardrails.

The guardrails trust the tool result, not the model: the raw forecast is taken from what
get_forecast actually returned, and the correction is clamped around that value.
"""

from __future__ import annotations

import json
import re

from pydantic import ValidationError

from agent.schema import Answer

MAX_TEMP_SHIFT_C = 3.0
# answer key of each scored variable (agent.dataset.SCORED_VARS), in the same order
ANSWER_KEYS = {"tmax": "tmax_c", "tmin": "tmin_c", "precip": "precip_mm"}
VALUE_KEYS = tuple(ANSWER_KEYS.values())


class AnswerError(ValueError):
    """The answer cannot be used; the message is shown to the model in the repair turn."""


def extract_json(text: str) -> dict:
    """Pull the JSON object out of the model's final text.

    A ```json fenced block is preferred; otherwise the text from the first "{" to the last
    "}" is parsed.

    Args:
        text: The model's final text.

    Returns:
        The parsed object.

    Raises:
        AnswerError: There is no JSON object, it does not parse, or it is not an object.
    """
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fenced:
        text = fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise AnswerError("no JSON object found")
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise AnswerError(f"invalid JSON ({exc.msg})") from exc
    if not isinstance(data, dict):
        raise AnswerError("the JSON is not an object")
    return data


def validate(answer: dict) -> dict:
    """Check that the answer has the shape the system prompt asks for (agent.schema).

    Args:
        answer: The parsed answer.

    Returns:
        The same answer, unchanged.

    Raises:
        AnswerError: A field is missing or has the wrong type or value; the message names
            each problem so the model can fix it in the repair turn.
    """
    try:
        Answer.validate_python(answer)
    except ValidationError as exc:
        problems = "; ".join(
            f"'{'.'.join(str(p) for p in err['loc'])}': {err['msg']}" for err in exc.errors()
        )
        raise AnswerError(problems or "the answer does not match the expected shape") from exc
    return answer


DAY_KEYS = (
    "date",
    "lead_days",
    "raw",
    "corrected",
    "confidence",
    "reasons",
    "evidence",
    "sky",
    "rain_chance",
)


def days_of(answer: dict | None) -> list[dict]:
    """The days of an ok answer, also for answers saved before answers had `days`.

    Args:
        answer: An answer, or None.

    Returns:
        Its `days`; for an older single-day answer, that answer as the only day; for any
        other answer, an empty list.
    """
    if not answer or answer.get("status") != "ok":
        return []
    if "days" in answer:
        return answer["days"]
    return [{key: answer[key] for key in DAY_KEYS if key in answer}]


def apply_guardrails(answer: dict, forecasts: dict[str, dict]) -> tuple[dict, list[str]]:
    """Make the answer safe, trusting the tool results over the model.

    Each day is checked against the get_forecast result for its own date: the raw values and
    lead come from that result; temperatures are clamped to within MAX_TEMP_SHIFT_C of the
    raw forecast, tmin may not exceed tmax, and rain may not be negative. A day with no
    forecast in this run is moved to `skipped`; when no day is left the answer becomes
    unsupported. Days are sorted by date, and a repeated date is kept once.

    Args:
        answer: A validated answer.
        forecasts: The run's successful get_forecast results, keyed by date.

    Returns:
        The safe answer and a list of what was changed.
    """
    if answer["status"] != "ok":
        return answer, []
    notes: list[str] = []
    kept: dict[str, dict] = {}
    skipped = list(answer.get("skipped", []))
    for day in answer["days"]:
        date = day["date"]
        if date in kept:
            notes.append(f"{date}: repeated day dropped")
            continue
        forecast = forecasts.get(date)
        if forecast is None:
            notes.append(f"{date}: rejected, no get_forecast result for this day in this run")
            skipped.append({"date": date, "reason": "no forecast was read for this day"})
            continue
        kept[date] = _guard_day(day, forecast, notes)
    if not kept:
        return {
            "status": "unsupported",
            "reason": "answer given without a forecast from get_forecast",
        }, notes
    answer["days"] = [kept[date] for date in sorted(kept)]
    answer["skipped"] = sorted(
        (s for s in skipped if s["date"] not in kept), key=lambda s: s["date"]
    )
    return answer, notes


def _guard_day(day: dict, tool_forecast: dict, notes: list[str]) -> dict:
    """Apply the guardrails to one day, in place, adding what changed to `notes`."""
    date = day["date"]
    truth = {k: tool_forecast["forecast"][k] for k in VALUE_KEYS}
    for key in VALUE_KEYS:
        if abs(day["raw"][key] - truth[key]) > 0.05:
            notes.append(
                f"{date}: raw.{key} {day['raw'][key]} replaced with the tool value {truth[key]}"
            )
    day["raw"] = truth
    day["lead_days"] = tool_forecast["lead_days"]
    corrected = day["corrected"]
    for key in ("tmax_c", "tmin_c"):
        lo, hi = truth[key] - MAX_TEMP_SHIFT_C, truth[key] + MAX_TEMP_SHIFT_C
        value = corrected[key]
        if not lo <= value <= hi:
            corrected[key] = round(min(max(value, lo), hi), 1)
            notes.append(
                f"{date}: corrected.{key} {value} clamped to {corrected[key]} "
                f"(max shift {MAX_TEMP_SHIFT_C} C)"
            )
    if corrected["tmin_c"] > corrected["tmax_c"]:
        notes.append(f"{date}: corrected tmin above tmax, both reset to raw")
        corrected["tmax_c"], corrected["tmin_c"] = truth["tmax_c"], truth["tmin_c"]
    if corrected["precip_mm"] < 0:
        notes.append(f"{date}: corrected.precip_mm {corrected['precip_mm']} raised to 0")
        corrected["precip_mm"] = 0.0
    return day
