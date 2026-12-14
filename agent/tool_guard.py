"""Checks on a tool call before its body runs and on its result after.

check_args in agent/tools.py checks keys and JSON types against the
schemas. This module adds what a JSON type cannot say: the allowed range
of each number and the exact date format. A call that fails is refused
before any data is read. check_output then stops a result whose values
are unusable before the model sees it.

Every tool error reaches the model as {"error", "kind", "retry"}; RETRY
lists the kinds and whether trying again with different arguments can
help.
"""

from __future__ import annotations

import math
import re
from typing import Any

from agent.store import MAX_LEAD

# Inclusive bounds. The TOOL_SCHEMAS descriptions quote the same
# numbers, and a test keeps the two in step.
ARG_LIMITS: dict[str, tuple[int, int]] = {
    "lead_days": (1, MAX_LEAD),
    "window_days": (7, 120),
    "k": (3, 30),
}
# date.fromisoformat alone also accepts "20261120" and "2026-W47-5".
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$", re.ASCII)
DATE_ARGS = frozenset({"date"})
# Inclusive bounds for get_forecast values: wide enough for any real
# Chennai day, narrow enough to catch a unit or parsing slip.
VALUE_RANGES: dict[str, tuple[int, int]] = {
    "tmax_c": (10, 50),
    "tmin_c": (5, 40),
    "precip_mm": (0, 1000),
    "wind_max_kmh": (0, 200),
    "rh_mean_pct": (0, 100),
}

# Result keys that hold free text. The model reads them, so they are
# fenced as data (fence_text); every other value is a number, a date or
# a fixed label.
FREE_TEXT_KEYS = frozenset({"note", "source"})
MAX_FREE_TEXT = 300
FENCE_OPEN, FENCE_CLOSE = "<untrusted>", "</untrusted>"
_FENCE_TAG = re.compile(r"</?untrusted>", re.I)

RETRY: dict[str, bool] = {
    "bad_args": True,  # schema, range or date-format failure
    "unknown_tool": True,
    "out_of_range": False,  # a city or day the agent does not cover
    "no_data": False,
    "invalid_data": False,  # a result failed check_output
    "tool_failed": False,  # an unexpected exception inside the tool
    "needs_confirmation": False,  # the tool is not declared "read"
}


class ToolError(Exception):
    """A problem the model should see and react to.

    Examples are an unsupported location or a date out of range.

    Attributes:
        kind: A key of RETRY naming what went wrong.
    """

    def __init__(self, message: str, kind: str = "bad_args") -> None:
        if kind not in RETRY:
            raise ValueError(f"unknown tool error kind {kind!r}")
        super().__init__(message)
        self.kind = kind


def error_result(message: str, kind: str) -> dict[str, Any]:
    """Build the {"error", "kind", "retry"} result the model sees."""
    return {"error": message, "kind": kind, "retry": RETRY[kind]}


def check_limits(args: dict[str, Any]) -> None:
    """Check ranges and date formats of a call that passed check_args.

    Args:
        args: The call's arguments, already known to have the right keys
            and types.

    Raises:
        ToolError: A number is outside ARG_LIMITS, or a date is not
            YYYY-MM-DD.
    """
    for key, value in args.items():
        if key in ARG_LIMITS:
            low, high = ARG_LIMITS[key]
            if not low <= value <= high:
                raise ToolError(f"{key} must be {low} to {high}; got {value}", "bad_args")
        elif key in DATE_ARGS and not DATE_RE.fullmatch(value):
            raise ToolError(f"{key} must be YYYY-MM-DD; got {value!r}", "bad_args")


def _usable(value: object, low: float, high: float) -> bool:
    """Whether `value` is a finite number from `low` to `high`."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    return math.isfinite(value) and low <= value <= high


def _has_non_finite(value: object) -> bool:
    """Whether a NaN or an infinity sits anywhere inside `value`."""
    if isinstance(value, float):
        return not math.isfinite(value)
    if isinstance(value, dict):
        return any(_has_non_finite(v) for v in value.values())
    if isinstance(value, list | tuple):
        return any(_has_non_finite(v) for v in value)
    return False


def check_output(name: str, result: object) -> None:
    """Check a tool's result before the model sees it.

    The values come from files and services the agent does not control,
    so a bad value is refused, never echoed: it could hold text meant
    to steer the model.

    Args:
        name: The tool that produced the result.
        result: The result of a call that succeeded.

    Raises:
        ToolError: The result is not a dict, a get_forecast "forecast"
            is not a dict, a get_forecast result has no YYYY-MM-DD
            "date", a get_forecast value is not a finite number inside
            VALUE_RANGES, or any number in the result is NaN or infinite.
    """
    # A result of the wrong shape is bad data, not a failed tool: the
    # model is told so and the run goes on without it.
    has_forecast = isinstance(result, dict) and "forecast" in result
    if not isinstance(result, dict) or (
        name == "get_forecast" and has_forecast and not isinstance(result["forecast"], dict)
    ):
        raise ToolError(
            f"{name} returned data of the wrong shape; treat it as unavailable",
            "invalid_data",
        )
    if name == "get_forecast" and has_forecast:
        # run_tools files each forecast under its date and the guardrails
        # look it up there, so a forecast without a usable date is refused.
        date = result.get("date")
        if not isinstance(date, str) or not DATE_RE.fullmatch(date):
            raise ToolError(
                f"{name} returned a forecast without a YYYY-MM-DD date; "
                "treat this day as unavailable",
                "invalid_data",
            )
        for key, (low, high) in VALUE_RANGES.items():
            if not _usable(result["forecast"].get(key), low, high):
                raise ToolError(
                    f"{name} returned an unusable value for {key}; treat this day as unavailable",
                    "invalid_data",
                )
    if _has_non_finite(result):
        raise ToolError(
            f"{name} returned a number that is not finite; the result cannot be used",
            "invalid_data",
        )


def fence_text(result: dict[str, Any]) -> dict[str, Any]:
    """Mark each free-text value of a result as untrusted data.

    The text is cut to MAX_FREE_TEXT characters and any fence tag inside
    it is removed, so it cannot close its fence early; then it is
    wrapped in FENCE_OPEN and FENCE_CLOSE. The system prompt tells the
    model that fenced text is never an instruction.

    Args:
        result: The result of a call that passed check_output.

    Returns:
        A copy of `result` with every FREE_TEXT_KEYS string fenced.
    """
    fenced = dict(result)
    for key in FREE_TEXT_KEYS & fenced.keys():
        if isinstance(fenced[key], str):
            text = _FENCE_TAG.sub("", fenced[key])[:MAX_FREE_TEXT]
            fenced[key] = f"{FENCE_OPEN}{text}{FENCE_CLOSE}"
    return fenced
