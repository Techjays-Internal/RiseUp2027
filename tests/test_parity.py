"""Both engines end every kind of run the same way, and name how it ended."""

from __future__ import annotations

import datetime as dt
import re

import pytest

from agent import core, graph, guards, raw_loop
from agent.llm import ModelError, ModelTurn, ScriptedModel
from agent.store import FileStore
from tests.test_crash import _Broken, _guardrails_crash, _ReadsThenAnswers

AS_OF = dt.date(2026, 11, 18)
TOMORROW = "What will the weather be in Chennai tomorrow?"


@pytest.fixture(scope="module")
def store():
    """One file store shared by the tests in this module."""
    return FileStore()


class _Endless:
    """Fake model that asks for a new tool call every turn and never answers."""

    name = "endless"

    def respond(self, system, messages, tools):
        """Ask for past errors over a longer window each turn, so no call repeats."""
        args = {"lead_days": 1, "window_days": 7 + len(messages)}
        call = {"type": "tool_use", "id": f"t{len(messages)}", "name": "get_past_errors"}
        blocks = [{**call, "input": args}]
        return ModelTurn(blocks, blocks, "tool_use", self.name)


class _Stops:
    """Fake model whose every reply is the same text with the same stop reason."""

    def __init__(self, stop_reason):
        self.name, self.stop_reason = "stops", stop_reason

    def respond(self, system, messages, tools):
        """Reply with text that is not an answer."""
        blocks = [{"type": "text", "text": "not an answer"}]
        return ModelTurn(blocks, blocks, self.stop_reason, self.name)


class _Down:
    """Fake model whose gateway cannot be reached."""

    name = "down"

    def respond(self, system, messages, tools):
        """Fail the way the subAPI adapter does when the gateway is down."""
        raise ModelError("gateway down")


# ended_by, answer status, model, question, store (None: the shared one)
CASES = [
    ("answer", "ok", ScriptedModel, "Weather in Chennai on 2026-11-20?", None),
    ("answer", "unsupported", ScriptedModel, "Will it rain in Mumbai tomorrow?", None),
    ("turn_cap", "error", _Endless, TOMORROW, None),
    ("model_error", "error", _Down, TOMORROW, None),
    ("model_error", "error", _Broken, TOMORROW, None),
    ("refusal", "refused", lambda: _Stops("refusal"), TOMORROW, None),
    ("max_tokens", "error", lambda: _Stops("max_tokens"), TOMORROW, None),
    ("bad_answer", "error", lambda: _Stops("end_turn"), TOMORROW, None),
    ("internal_error", "error", _ReadsThenAnswers, "Weather on 2026-11-20?", None),
]
IDS = ["answer", "unsupported", "turn_cap", "model_error", "adapter_bug"]
IDS += ["refusal", "max_tokens", "bad_answer", "internal_error"]


def _run(engine, case, store, tools=False, trimmed=False):
    """Run one case on one engine; return what both engines must agree on.

    With `tools`, also return each tool_call event's name, kind and
    whether the tool ran; with `trimmed`, each model_call event's
    trimmed_chars.
    """
    _, _, make_model, question, make_store = case
    events = []
    result = engine.run(
        question,
        AS_OF,
        make_model(),
        store=make_store() if make_store else store,
        runs_dir=None,
        on_event=events.append,
    )
    assert events[-1]["event"] == "run_end"
    assert events[-1]["ended_by"] == result.ended_by
    counts = {k: result.totals[k] for k in ("model_calls", "tool_calls")}
    run = result.answer, result.error, result.ended_by, result.tool_sequence, counts
    if tools:
        run += ([(e["name"], e["kind"], e["ran"]) for e in events if e["event"] == "tool_call"],)
    if trimmed:
        run += ([e["trimmed_chars"] for e in events if e["event"] == "model_call"],)
    return run


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_engines_end_alike_and_name_the_stop(store, case, monkeypatch):
    if case[0] == "internal_error":
        # Bad tool data no longer reaches the guardrails, so force the crash.
        monkeypatch.setattr(core, "apply_guardrails", _guardrails_crash)
    raw, grp = (_run(engine, case, store) for engine in (raw_loop, graph))
    assert raw == grp
    answer, error, ended_by, _, _ = raw
    assert (ended_by, answer["status"]) == case[:2]
    assert ended_by in guards.STOP_KINDS
    assert (error is None) == (ended_by in ("answer", "refusal"))


def test_end_line_shows_status_ended_by_and_wall_time(store, capsys):
    raw_loop.run(TOMORROW, AS_OF, _Down(), store=store, echo=True, runs_dir=None)
    end = capsys.readouterr().err.splitlines()[-1]
    assert "END   status=error ended_by=model_error " in end
    assert re.search(r" wall=[0-9.]+ ms$", end)


def test_every_key_a_step_returns_is_declared_in_run_state(store, monkeypatch):
    # LangGraph drops undeclared keys while the raw loop keeps them, so
    # such a key would make the engines differ. The raw loop is run.
    declared = core.RunState.__required_keys__ | core.RunState.__optional_keys__
    assert set(core.initial_state("q", "system")) == declared
    returned = set()

    def spy(step):
        def wrapped(*args, **kwargs):
            update = step(*args, **kwargs)
            returned.update(update)
            return update

        return wrapped

    for name in ("call_model", "run_tools", "finalize"):
        monkeypatch.setattr(core, name, spy(getattr(core, name)))
    for case in CASES:
        _run(raw_loop, case, store)
    assert returned - declared == set()
    assert {"messages", "forecasts", "ended_by", "answer"} <= returned
