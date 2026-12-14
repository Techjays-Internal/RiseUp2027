"""The three tools the agent can call, with their JSON schemas.

Every tool runs inside a ToolContext that fixes the asking day (`as_of`), so the model
cannot ask for data that did not exist yet. Tools return plain dicts; a problem comes
back as {"error", "kind", "retry"} (agent/tool_guard.py) and is
sent to the model as an error tool_result.
"""

from __future__ import annotations

import datetime as dt
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from agent import analysis
from agent.output import ANSWER_KEYS
from agent.sources import open_meteo as om
from agent.store import MAX_LEAD, FileStore, Store, save_live_forecast
from agent.tool_guard import (
    DATE_RE,
    ToolError,
    check_limits,
    check_output,
    error_result,
    fence_text,
)
from agent.trace import elapsed_ms

log = logging.getLogger(__name__)

SUPPORTED_LOCATIONS = {"chennai", "madras"}


@dataclass
class ToolContext:
    """What every tool call runs inside.

    Attributes:
        store: Where the tools read data.
        as_of: The asking day; nothing after it is visible.
        allow_live_fetch: Fetch and save today's live forecast when asked about the real
            today.
        calls: Names of the tools called so far whose arguments passed,
            and that were confirmed when they needed it, in order.
        confirm: Asked with the tool name and arguments before a tool
            not declared "read" runs, with a copy of the arguments; only
            True lets it run. None, or a callback that raises, refuses.
    """

    store: Store
    as_of: dt.date
    allow_live_fetch: bool = True
    calls: list[str] = field(default_factory=list)
    confirm: Callable[[str, dict], bool] | None = None

    def lead_for(self, day: dt.date) -> int:
        """How many days ahead of the asking day `day` is, if that is supported.

        Args:
            day: The target day.

        Returns:
            The lead time in days, 1 to MAX_LEAD.

        Raises:
            ToolError: The day is not 1 to MAX_LEAD days ahead, or the asking day is before
                the store's first day.
        """
        lead = (day - self.as_of).days
        if lead < 1:
            raise ToolError(
                f"{day} is not in the future of {self.as_of}; "
                f"only 1 to {MAX_LEAD} days ahead are supported",
                "out_of_range",
            )
        if lead > MAX_LEAD:
            raise ToolError(
                f"{day} is {lead} days ahead of {self.as_of}; "
                f"only 1 to {MAX_LEAD} days ahead are supported",
                "out_of_range",
            )
        if self.as_of < self.store.first_day():
            raise ToolError(f"no data before {self.store.first_day()}", "out_of_range")
        return lead


def _parse_date(value: str) -> dt.date:
    """Parse a YYYY-MM-DD string, raising ToolError when it is not one."""
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ToolError(f"date must be a real calendar day; got {value!r}", "bad_args") from exc


def _ensure_live_forecast(ctx: ToolContext) -> None:
    """When asked about the real today, save today's forecast once so the store can serve it."""
    if not ctx.allow_live_fetch or ctx.as_of != dt.date.today():
        return
    if not isinstance(ctx.store, FileStore):
        return
    if ctx.store._live(ctx.as_of) is None:
        save_live_forecast(om.fetch_live_forecast(om.CHENNAI), ctx.as_of, ctx.store.live_dir)


def get_forecast(ctx: ToolContext, location: str, date: str) -> dict[str, Any]:
    """Tool: the raw forecast for one day, as issued on the asking day.

    Args:
        ctx: The tool context.
        location: City name; only Chennai (or Madras) is supported.
        date: Target day, YYYY-MM-DD.

    Returns:
        The location, date, issue day, lead time, forecast values and data source.

    Raises:
        ToolError: Unsupported location, bad or out-of-range date, or no stored forecast.
    """
    if location.strip().lower() not in SUPPORTED_LOCATIONS:
        raise ToolError(
            f"location {location!r} is not supported; this agent only covers Chennai",
            "out_of_range",
        )
    day = _parse_date(date)
    lead = ctx.lead_for(day)
    _ensure_live_forecast(ctx)
    fc = ctx.store.forecast(day, lead, ctx.as_of)
    if fc is None:
        raise ToolError(f"no forecast for {day} issued on {ctx.as_of} is stored", "no_data")
    return {
        "location": "Chennai",
        "date": day.isoformat(),
        "issued_on": ctx.as_of.isoformat(),
        "lead_days": lead,
        "forecast": {
            **{key: fc[var] for var, key in ANSWER_KEYS.items()},
            "wind_max_kmh": fc["wind"],
            "rh_mean_pct": fc["rh"],
        },
        "source": "Open-Meteo (CC BY 4.0)",
    }


def get_past_errors(ctx: ToolContext, lead_days: int, window_days: int) -> dict[str, Any]:
    """Tool: how wrong the forecast has been lately at this lead time.

    Args:
        ctx: The tool context.
        lead_days: Lead time in days, 1 to MAX_LEAD.
        window_days: How many recent known days to use, 7 to 120.

    Returns:
        The output of `analysis.recent_errors` plus a note on the error sign.

    Raises:
        ToolError: No outcome is known yet.
    """
    out = analysis.recent_errors(ctx.store, lead_days, ctx.as_of, window_days)
    if not out.get("n_days"):
        raise ToolError("no past days with known outcomes yet", "no_data")
    out["note"] = "error = forecast - actual; positive means the forecast was too high"
    return out


def find_similar_days(ctx: ToolContext, date: str, k: int) -> dict[str, Any]:
    """Tool: past days whose forecast looked like this one, and how wrong it was then.

    Args:
        ctx: The tool context.
        date: Target day, YYYY-MM-DD.
        k: Number of similar days, 3 to 30.

    Returns:
        The output of `analysis.similar_days` plus a note on the error sign.

    Raises:
        ToolError: Bad or out-of-range date, or too little history.
    """
    day = _parse_date(date)
    lead = ctx.lead_for(day)
    out = analysis.similar_days(ctx.store, day, lead, ctx.as_of, k)
    if "error" in out:
        raise ToolError(out["error"], "no_data")
    out["note"] = (
        "error = forecast - actual; neighbours come only from days whose outcome was known"
    )
    return out


TOOLS: dict[str, Callable[..., dict[str, Any]]] = {
    "get_forecast": get_forecast,
    "get_past_errors": get_past_errors,
    "find_similar_days": find_similar_days,
}
# Each tool's effect: "read", or a name for a change to data. run_tool
# runs a tool that is not "read", or is missing here, only when
# ctx.confirm approves.
EFFECTS: dict[str, str] = {
    "get_forecast": "read",
    "get_past_errors": "read",
    "find_similar_days": "read",
}

# Strict schemas accept a pattern but not minimum or maximum, so the
# number ranges stay in the descriptions and in tool_guard.ARG_LIMITS.
_DATE_PROP = {
    "type": "string",
    "pattern": DATE_RE.pattern,
    "description": "Target day, YYYY-MM-DD",
}

TOOL_SCHEMAS = [
    {
        "name": "get_forecast",
        "description": (
            "Get the raw weather forecast for one day, as it was issued on the asking day. "
            "Call this first. Only Chennai is supported, 1 to 5 days ahead."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "location": {"type": "string", "description": "City name, e.g. Chennai"},
                "date": _DATE_PROP,
            },
            "required": ["location", "date"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_past_errors",
        "description": (
            "How wrong the forecast has been recently at this lead time (mean, median, MAE of "
            "forecast minus actual for tmax, tmin, precip), plus the same month in past years."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "lead_days": {"type": "integer", "description": "Days ahead, 1 to 5"},
                "window_days": {
                    "type": "integer",
                    "description": "How many recent known days, 7 to 120; 30 is a good default",
                },
            },
            "required": ["lead_days", "window_days"],
            "additionalProperties": False,
        },
    },
    {
        "name": "find_similar_days",
        "description": (
            "Find past days whose forecast looked most like this day's forecast "
            "(temperature, rain, wind, humidity, season) and report how wrong the forecast "
            "was on those days."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "date": _DATE_PROP,
                "k": {
                    "type": "integer",
                    "description": "Number of similar days, 3 to 30; 10 is a good default",
                },
            },
            "required": ["date", "k"],
            "additionalProperties": False,
        },
    },
]


_JSON_TYPES = {"string": str, "integer": int}
_SCHEMAS = {t["name"]: t["input_schema"] for t in TOOL_SCHEMAS}


def check_args(name: str, args: object) -> None:
    """Check a call against its schema.

    The Claude API enforces strict schemas itself; an OpenAI-style gateway such as subAPI
    does not, so every call is checked here too.

    Args:
        name: Tool name; must be a key of TOOL_SCHEMAS.
        args: The call's arguments.

    Raises:
        ToolError: The arguments are not an object, have missing or unexpected keys, or a
            value has the wrong type.
    """
    schema = _SCHEMAS[name]
    if not isinstance(args, dict):
        raise ToolError(f"arguments for {name} must be a JSON object", "bad_args")
    missing = [k for k in schema["required"] if k not in args]
    extra = [k for k in args if k not in schema["properties"]]
    if missing or extra:
        raise ToolError(
            f"bad arguments for {name}: missing {missing}, unexpected {extra}", "bad_args"
        )
    for key, value in args.items():
        want = _JSON_TYPES[schema["properties"][key]["type"]]
        if not isinstance(value, want) or isinstance(value, bool):
            raise ToolError(
                f"bad arguments for {name}: {key} must be {schema['properties'][key]['type']}",
                "bad_args",
            )


def _confirmed(ctx: ToolContext, name: str, args: dict) -> bool:
    """Ask ctx.confirm about a call; only a plain True is a yes."""
    if ctx.confirm is None:
        return False
    try:
        return ctx.confirm(name, dict(args)) is True
    except Exception:  # a broken callback is a no, not a failed tool
        log.exception("confirmation for %s failed", name)
        return False


def run_tool(ctx: ToolContext, name: str, args: dict) -> tuple[dict, bool, float]:
    """Run one tool call; problems come back as an error result, never as an exception.

    A tool not declared "read" in EFFECTS runs only when ctx.confirm
    approves that exact call.

    Args:
        ctx: The tool context; the call is added to `ctx.calls` once its
            arguments pass the checks and any confirmation it needs.
        name: Tool name.
        args: The call's arguments.

    Returns:
        (result, is_error, latency_ms).
    """
    start = time.perf_counter()
    try:
        fn = TOOLS.get(name)
        if fn is None:
            raise ToolError(f"unknown tool {name!r}; use {', '.join(TOOLS)}", "unknown_tool")
        check_args(name, args)
        check_limits(args)
        if EFFECTS.get(name) != "read" and not _confirmed(ctx, name, args):
            raise ToolError(
                "this tool changes data and needs the user's confirmation", "needs_confirmation"
            )
        ctx.calls.append(name)
        result, is_error = fn(ctx, **args), False
        check_output(name, result)
        result = fence_text(result)
    except ToolError as exc:
        result, is_error = error_result(str(exc), exc.kind), True
    except Exception:  # a failure inside the tool (data store, network) must not end the run
        log.exception("tool %s failed unexpectedly", name)
        message = f"{name} failed unexpectedly; the data could not be read"
        result, is_error = error_result(message, "tool_failed"), True
    ms = elapsed_ms(start)
    if is_error:
        log.info("tool %s returned an error in %.1f ms: %s", name, ms, result["error"])
    else:
        log.info("tool %s ok in %.1f ms", name, ms)
    return result, is_error, ms
