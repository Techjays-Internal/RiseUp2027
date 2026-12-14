"""The "after" lines of docs/failure-analysis-week2.md, "Before and after".

Each test reruns one probe from that section on both engines and checks
the exact line the doc prints, so the doc cannot drift from the code.
tool_calls here is len(tool_sequence), the tools that ran, as in the doc.
Only the scripted model and a fake model are used.
"""

from __future__ import annotations

import datetime as dt

import pytest

from agent import graph, raw_loop
from agent.llm import ModelTurn, ScriptedModel
from agent.store import FileStore

FORECAST_ARGS = {"location": "Chennai", "date": "2026-11-20"}


@pytest.fixture(scope="module")
def store():
    """One file store shared by the tests in this module."""
    return FileStore()


class _SameCall:
    """Fake model that asks for the same get_forecast call n times a turn."""

    name = "same-call"

    def __init__(self, n):
        self.n = n

    def respond(self, system, messages, tools):
        """Ask for n identical calls, with ids unique to the turn."""
        blocks = [
            {
                "type": "tool_use",
                "id": f"t{len(messages)}-{i}",
                "name": "get_forecast",
                "input": dict(FORECAST_ARGS),
            }
            for i in range(self.n)
        ]
        return ModelTurn(blocks, blocks, "tool_use", self.name)


def _line(result):
    """The probe's output line, as the doc shows it."""
    return (
        f"status={result.answer['status']} model_calls={result.totals['model_calls']} "
        f"tool_calls={len(result.tool_sequence)} error={result.error}"
    )


@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_e01_after_line(store, engine):
    # Before W2-02 this question crashed with KeyError: 'recent'.
    result = engine.run(
        "What will the weather be in Chennai tomorrow?",
        dt.date(2024, 1, 25),
        ScriptedModel(),
        store=store,
        runs_dir=None,
    )
    assert _line(result) == "status=ok model_calls=3 tool_calls=3 error=None"


@pytest.mark.parametrize(
    "per_turn, expected",
    [
        # Before W2-12: 6 model calls and 300 tool calls, ended by MAX_TURNS.
        (
            50,
            "status=error model_calls=1 tool_calls=0 error=stopped before running "
            "50 more tool calls: 0 already made, limit 20",
        ),
        # Before W2-12: 6 model calls and 6 tool calls, ended by MAX_TURNS.
        (
            1,
            "status=error model_calls=3 tool_calls=1 error=stopped: get_forecast "
            "was asked for 3 times with the same arguments",
        ),
    ],
)
@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_loop_probe_after_line(store, engine, per_turn, expected):
    result = engine.run(
        "What will the weather be in Chennai on 2026-11-20?",
        dt.date(2026, 11, 18),
        _SameCall(per_turn),
        store=store,
        runs_dir=None,
    )
    assert _line(result) == expected
