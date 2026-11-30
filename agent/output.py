"""Parse and check the model's final answer, then apply the guardrails.

The guardrails trust the tool result, not the model: the raw forecast is taken from what
get_forecast actually returned, and the correction is clamped around that value.
"""

from __future__ import annotations

import json
import re

MAX_TEMP_SHIFT_C = 3.0
CONFIDENCE = {"low", "medium", "high"}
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
    """Check that the answer has the shape the system prompt asks for.

    Args:
        answer: The parsed answer.

    Returns:
        The same answer, unchanged.

    Raises:
        AnswerError: A field is missing or has the wrong type or value.
    """
    status = answer.get("status")
    if status == "unsupported":
        if not isinstance(answer.get("reason"), str) or not answer["reason"].strip():
            raise AnswerError("an unsupported answer needs a 'reason'")
        return answer
    if status != "ok":
        raise AnswerError("'status' must be 'ok' or 'unsupported'")
    for part in ("raw", "corrected"):
        values = answer.get(part)
        if not isinstance(values, dict):
            raise AnswerError(f"'{part}' must be an object")
        for key in VALUE_KEYS:
            if not isinstance(values.get(key), (int, float)):
                raise AnswerError(f"'{part}.{key}' must be a number")
    if answer.get("confidence") not in CONFIDENCE:
        raise AnswerError("'confidence' must be low, medium or high")
    reasons = answer.get("reasons")
    if (
        not isinstance(reasons, list)
        or not reasons
        or not all(isinstance(r, str) for r in reasons)
    ):
        raise AnswerError("'reasons' must be a non-empty list of strings")
    return answer


def apply_guardrails(answer: dict, tool_forecast: dict | None) -> tuple[dict, list[str]]:
    """Make the answer safe, trusting the tool result over the model.

    The raw values, date and lead come from the get_forecast result; temperatures are
    clamped to within MAX_TEMP_SHIFT_C of the raw forecast, tmin may not exceed tmax, and
    rain may not be negative. The answer dict is changed in place.

    Args:
        answer: A validated answer.
        tool_forecast: The successful get_forecast result of this run, or None.

    Returns:
        The safe answer and a list of what was changed.
    """
    if answer["status"] != "ok":
        return answer, []
    notes: list[str] = []
    if tool_forecast is None:
        return {
            "status": "unsupported",
            "reason": "answer given without a forecast from get_forecast",
        }, ["rejected: no get_forecast result in this run"]
    truth = {k: tool_forecast["forecast"][k] for k in VALUE_KEYS}
    for key in VALUE_KEYS:
        if abs(answer["raw"][key] - truth[key]) > 0.05:
            notes.append(
                f"raw.{key} {answer['raw'][key]} replaced with the tool value {truth[key]}"
            )
    answer["raw"] = truth
    if answer.get("date") != tool_forecast["date"]:
        notes.append(f"date {answer.get('date')} replaced with {tool_forecast['date']}")
        answer["date"] = tool_forecast["date"]
    answer["lead_days"] = tool_forecast["lead_days"]
    for key in ("tmax_c", "tmin_c"):
        lo, hi = truth[key] - MAX_TEMP_SHIFT_C, truth[key] + MAX_TEMP_SHIFT_C
        value = answer["corrected"][key]
        if not lo <= value <= hi:
            answer["corrected"][key] = round(min(max(value, lo), hi), 1)
            notes.append(
                f"corrected.{key} {value} clamped to {answer['corrected'][key]} "
                f"(max shift {MAX_TEMP_SHIFT_C} C)"
            )
    if answer["corrected"]["tmin_c"] > answer["corrected"]["tmax_c"]:
        notes.append("corrected tmin above tmax: both reset to raw")
        answer["corrected"]["tmax_c"], answer["corrected"]["tmin_c"] = (
            truth["tmax_c"],
            truth["tmin_c"],
        )
    if answer["corrected"]["precip_mm"] < 0:
        notes.append(f"corrected.precip_mm {answer['corrected']['precip_mm']} raised to 0")
        answer["corrected"]["precip_mm"] = 0.0
    return answer, notes
