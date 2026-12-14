"""Tool input guard: limits and dates are checked before a tool runs."""

from __future__ import annotations

import ast
import datetime as dt
import inspect

import pytest

from agent import tool_guard, tools
from agent.store import FileStore
from agent.tool_guard import ARG_LIMITS, DATE_ARGS, DATE_RE, RETRY
from agent.tools import ToolContext, run_tool

AS_OF = dt.date(2026, 11, 18)


@pytest.fixture(scope="module")
def store():
    """One file store shared by the tests in this module."""
    return FileStore()


@pytest.fixture
def ctx(store):
    """A fresh tool context on AS_OF that never fetches live data."""
    return ToolContext(store, AS_OF, allow_live_fetch=False)


def _stub(monkeypatch, name):
    """Replace a tool body with a stub; returns the calls it saw."""
    seen = []
    monkeypatch.setitem(tools.TOOLS, name, lambda _ctx, **kw: seen.append(kw) or {"ok": 1})
    return seen


@pytest.mark.parametrize("date", ["20261120", "2026-W47-5", "20/11/2026", "2026-11-20\n"])
@pytest.mark.parametrize(
    "name, args",
    [("get_forecast", {"location": "Chennai"}), ("find_similar_days", {"k": 10})],
)
def test_bad_date_is_rejected_before_the_tool_runs(ctx, monkeypatch, name, args, date):
    seen = _stub(monkeypatch, name)
    result, is_error, _ = run_tool(ctx, name, {**args, "date": date})
    assert is_error and "YYYY-MM-DD" in result["error"]
    assert (result["kind"], result["retry"]) == ("bad_args", True)
    assert seen == []


@pytest.mark.parametrize(
    "name, args, key",
    [
        ("get_past_errors", {"lead_days": 0, "window_days": 30}, "lead_days"),
        ("get_past_errors", {"lead_days": 6, "window_days": 30}, "lead_days"),
        ("get_past_errors", {"lead_days": 2, "window_days": 6}, "window_days"),
        ("get_past_errors", {"lead_days": 2, "window_days": 121}, "window_days"),
        ("find_similar_days", {"date": "2026-11-20", "k": 2}, "k"),
        ("find_similar_days", {"date": "2026-11-20", "k": 31}, "k"),
    ],
)
def test_out_of_range_argument_is_rejected(ctx, monkeypatch, name, args, key):
    seen = _stub(monkeypatch, name)
    result, is_error, _ = run_tool(ctx, name, args)
    low, high = ARG_LIMITS[key]
    assert is_error and result["error"] == f"{key} must be {low} to {high}; got {args[key]}"
    assert (result["kind"], result["retry"]) == ("bad_args", True)
    assert seen == []


@pytest.mark.parametrize(
    "name, args",
    [
        ("get_past_errors", {"lead_days": 1, "window_days": 7}),
        ("get_past_errors", {"lead_days": 5, "window_days": 120}),
        ("find_similar_days", {"date": "2026-11-20", "k": 3}),
        ("find_similar_days", {"date": "2026-11-20", "k": 30}),
        ("get_forecast", {"location": "Chennai", "date": "2026-11-20"}),
    ],
)
def test_arguments_at_the_limits_reach_the_tool(ctx, monkeypatch, name, args):
    seen = _stub(monkeypatch, name)
    result, is_error, _ = run_tool(ctx, name, args)
    assert not is_error and result == {"ok": 1}
    assert seen == [args]


def test_unknown_tool_lists_the_valid_tools(ctx):
    result, is_error, _ = run_tool(ctx, "get_weather", {})
    assert is_error and (result["kind"], result["retry"]) == ("unknown_tool", True)
    assert all(name in result["error"] for name in tools.TOOLS)


@pytest.mark.parametrize(
    "name, args, kind",
    [
        ("get_past_errors", {"lead_days": "2", "window_days": 30}, "bad_args"),
        ("get_forecast", {"location": "Chennai", "date": "2026-13-45"}, "bad_args"),
        ("get_forecast", {"location": "Mumbai", "date": "2026-11-19"}, "out_of_range"),
        ("find_similar_days", {"date": "2026-11-27", "k": 10}, "out_of_range"),
        ("get_weather", {}, "unknown_tool"),
    ],
)
def test_every_error_has_the_envelope(ctx, name, args, kind):
    result, is_error, _ = run_tool(ctx, name, args)
    assert is_error and set(result) == {"error", "kind", "retry"}
    assert result["kind"] == kind and result["retry"] is RETRY[kind]


def test_impossible_calendar_day_is_named(ctx):
    result, _, _ = run_tool(ctx, "get_forecast", {"location": "Chennai", "date": "2026-13-45"})
    assert result["error"] == "date must be a real calendar day; got '2026-13-45'"


def test_missing_data_is_no_data(ctx, monkeypatch):
    monkeypatch.setattr(ctx.store, "forecast", lambda *_a: None)
    result, _, _ = run_tool(ctx, "get_forecast", {"location": "Chennai", "date": "2026-11-20"})
    assert (result["kind"], result["retry"]) == ("no_data", False)


def test_too_little_history_is_no_data(ctx, monkeypatch):
    """A smaller k would give a weak answer too, so no retry hint."""
    shortage = {"error": "only 2 past days with known outcomes; need at least 10"}
    monkeypatch.setattr(tools.analysis, "similar_days", lambda *_a: shortage)
    result, _, _ = run_tool(ctx, "find_similar_days", {"date": "2026-11-20", "k": 10})
    assert result == {**shortage, "kind": "no_data", "retry": False}


def test_type_error_inside_a_tool_is_logged_and_not_echoed(ctx, monkeypatch, caplog):
    def broken(_ctx, **_kw):
        raise TypeError("secret detail")

    monkeypatch.setitem(tools.TOOLS, "get_past_errors", broken)
    result, is_error, _ = run_tool(ctx, "get_past_errors", {"lead_days": 2, "window_days": 30})
    assert is_error and (result["kind"], result["retry"]) == ("tool_failed", False)
    assert "failed unexpectedly" in result["error"] and "secret" not in result["error"]
    assert any(r.exc_info for r in caplog.records)


def test_every_raise_names_its_kind():
    """The default kind hints a retry, so no raise may lean on it."""
    for module in (tools, tool_guard):
        calls = [
            node.exc
            for node in ast.walk(ast.parse(inspect.getsource(module)))
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call)
            if getattr(node.exc.func, "id", "") == "ToolError"
        ]
        assert calls and all(len(c.args) + len(c.keywords) == 2 for c in calls)


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError, match="kind"):
        tools.ToolError("x", kind="oops")


def test_only_calls_whose_arguments_pass_are_counted(ctx):
    run_tool(ctx, "get_weather", {})
    run_tool(ctx, "get_past_errors", {"lead_days": 9, "window_days": 30})
    run_tool(ctx, "find_similar_days", {"date": "20261120", "k": 10})
    assert ctx.calls == []
    run_tool(ctx, "get_forecast", {"location": "Mumbai", "date": "2026-11-19"})
    run_tool(ctx, "get_past_errors", {"lead_days": 2, "window_days": 30})
    assert ctx.calls == ["get_forecast", "get_past_errors"]


def test_schemas_carry_the_date_pattern_and_the_limits_text():
    for schema in tools.TOOL_SCHEMAS:
        assert schema["strict"] is True
        for key, prop in schema["input_schema"]["properties"].items():
            # Strict mode refuses minimum and maximum.
            assert "minimum" not in prop and "maximum" not in prop
            if key in DATE_ARGS:
                assert prop["pattern"] == DATE_RE.pattern
            if key in ARG_LIMITS:
                low, high = ARG_LIMITS[key]
                assert f"{low} to {high}" in prop["description"]
