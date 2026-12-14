"""A get_forecast result with no usable date is refused, not a crash.

run_tools files each forecast under its "date" so the guardrails can
check the answer against it. A result missing that key, or holding a
date that is not a YYYY-MM-DD string, must reach the model as an
{error, kind, retry} result, and the run must still end in an answer.
"""

from __future__ import annotations

import datetime as dt
import json

import pytest

from agent import graph, raw_loop, tools
from agent.llm import ScriptedModel
from agent.store import FileStore
from agent.tool_guard import RETRY

AS_OF = dt.date(2026, 11, 18)
# Words that only show up when an exception's own text leaks out.
LEAKS = ("Traceback", "KeyError", "TypeError", "'date'")

# How the "date" of an otherwise good result goes wrong.
BAD_DATES = {
    "missing": lambda r: {k: v for k, v in r.items() if k != "date"},
    "none": lambda r: {**r, "date": None},
    "number": lambda r: {**r, "date": 20261120},
    "not_iso": lambda r: {**r, "date": "20/11/2026"},
}


class _Recording(ScriptedModel):
    """The scripted model, keeping every tool result it is sent."""

    def __init__(self):
        self.seen = []

    def respond(self, system, messages, tools):
        """Record the tool results of the latest turn, then follow the script."""
        last = messages[-1]["content"]
        if isinstance(last, list):
            self.seen += [b for b in last if b.get("type") == "tool_result"]
        return super().respond(system, messages, tools)


def _break_date(monkeypatch, how, bad_day):
    """Make get_forecast return a result whose date is broken by `how` for `bad_day`."""
    real = tools.TOOLS["get_forecast"]

    def broken(ctx, **args):
        result = real(ctx, **args)
        return BAD_DATES[how](result) if args.get("date") == bad_day else result

    monkeypatch.setitem(tools.TOOLS, "get_forecast", broken)


def _run(engine, question):
    """Run one question on the file store; return the result and the model."""
    model = _Recording()
    result = engine.run(question, AS_OF, model, store=FileStore(), runs_dir=None)
    return result, model


def _errors_sent(model):
    """The error tool results the model was sent, parsed."""
    return [json.loads(b["content"]) for b in model.seen if b["is_error"]]


@pytest.mark.parametrize("how", list(BAD_DATES))
@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_forecast_without_a_usable_date_is_refused(engine, how, monkeypatch):
    _break_date(monkeypatch, how, "2026-11-20")
    result, model = _run(engine, "Weather on 2026-11-20?")
    assert result.ended_by == "answer" and result.error is None
    (error,) = _errors_sent(model)
    assert set(error) == {"error", "kind", "retry"}
    assert (error["kind"], error["retry"]) == ("invalid_data", RETRY["invalid_data"])
    assert error["retry"] is False
    assert not any(word in error["error"] for word in LEAKS)
    assert result.answer["status"] == "unsupported"


@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_missing_date_on_one_day_keeps_the_other(engine, monkeypatch):
    _break_date(monkeypatch, "missing", "2026-11-20")
    result, _ = _run(engine, "Weather on 2026-11-20 and 2026-11-21?")
    assert result.ended_by == "answer" and result.error is None
    assert [d["date"] for d in result.answer["days"]] == ["2026-11-21"]
    assert [s["date"] for s in result.answer["skipped"]] == ["2026-11-20"]
