"""A tool or its store returns the wrong type: the run ends in an answer that says so.

The model must get an {error, kind, retry} result it can act on, never
raw Python exception text, and the final answer either recovers or tells
the user the data is unavailable.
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
BAD_DAY = dt.date(2026, 11, 20)
# Words that only show up when an exception's own text leaks out.
LEAKS = ("Traceback", "TypeError", "KeyError", "AttributeError", "indices", "object")

# How the store's forecast for BAD_DAY goes wrong.
WRONG = {
    "string": lambda fc: "tmax=31.0;tmin=22.0",
    "list": lambda fc: list(fc.values()),
    "number_as_string": lambda fc: {**fc, "tmax": "31.0"},
}


class _WrongTypeStore(FileStore):
    """File store whose forecast for BAD_DAY comes back as the wrong type."""

    def __init__(self, how):
        super().__init__()
        self.how = how

    def forecast(self, day, lead, as_of):
        """The stored forecast, broken by `how` for BAD_DAY only."""
        fc = super().forecast(day, lead, as_of)
        return WRONG[self.how](fc) if day == BAD_DAY and fc else fc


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


def _errors_sent(model):
    """The error tool results the model was sent, parsed."""
    return [json.loads(b["content"]) for b in model.seen if b["is_error"]]


def _assert_actionable(error):
    """An error result is {error, kind, retry} with no exception text in it."""
    assert set(error) == {"error", "kind", "retry"}
    assert error["kind"] in ("tool_failed", "invalid_data")
    assert error["retry"] is RETRY[error["kind"]]
    assert not any(word in error["error"] for word in LEAKS)


def _run(engine, question, store):
    """Run one question; return the result and the recording model."""
    model = _Recording()
    result = engine.run(question, AS_OF, model, store=store, runs_dir=None)
    return result, model


@pytest.mark.parametrize("how", list(WRONG))
@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_wrong_type_tells_the_user_the_data_is_unavailable(engine, how):
    result, model = _run(engine, "Weather on 2026-11-20?", _WrongTypeStore(how))
    assert result.ended_by == "answer" and result.error is None
    (error,) = _errors_sent(model)
    _assert_actionable(error)
    # No day was built on the bad data; the answer says why.
    assert result.answer["status"] == "unsupported"
    assert result.answer["reason"] == error["error"]


@pytest.mark.parametrize("how", list(WRONG))
@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_wrong_type_on_one_day_recovers_with_the_other(engine, how):
    question = "Weather on 2026-11-20 and 2026-11-21?"
    result, model = _run(engine, question, _WrongTypeStore(how))
    assert result.ended_by == "answer" and result.error is None
    for error in _errors_sent(model):
        _assert_actionable(error)
    assert result.answer["status"] == "ok"
    assert [d["date"] for d in result.answer["days"]] == ["2026-11-21"]
    assert [s["date"] for s in result.answer["skipped"]] == ["2026-11-20"]


# What a broken get_forecast itself hands back in place of its usual dict.
BAD_RESULTS = {
    "string": "tmax=31.0",
    "list": [{"tmax_c": 31.0}],
    "forecast_not_a_dict": {"date": "2026-11-20", "forecast": "31.0"},
}


@pytest.mark.parametrize("how", list(BAD_RESULTS))
@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_tool_returning_the_wrong_type_is_refused(engine, how, monkeypatch):
    monkeypatch.setitem(tools.TOOLS, "get_forecast", lambda ctx, **args: BAD_RESULTS[how])
    result, model = _run(engine, "Weather on 2026-11-20?", FileStore())
    assert result.ended_by == "answer" and result.error is None
    (error,) = _errors_sent(model)
    _assert_actionable(error)
    # The shape is wrong, not the tool: the model is told the data is bad.
    assert error["kind"] == "invalid_data"
    assert result.answer["status"] == "unsupported"
