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


def check_output(name: str, result: dict[str, Any]) -> None:
    """Check a tool's result before the model sees it.

    The values come from files and services the agent does not control,
    so a bad value is refused, never echoed: it could hold text meant
    to steer the model.

    Args:
        name: The tool that produced the result.
        result: The result of a call that succeeded.

    Raises:
        ToolError: A get_forecast value is not a finite number inside
            VALUE_RANGES, or any number in the result is NaN or
            infinite.
    """
    if name == "get_forecast" and "forecast" in result:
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
