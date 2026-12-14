"""The tool-call cap and loop detection, alone and on both engines."""

from __future__ import annotations

import json

from agent import graph, guards, raw_loop
from agent.llm import ModelTurn, ScriptedModel
from tests import test_budgets, test_parity
from tests.test_parity import TOMORROW

store = test_parity.store  # one shared file store, as in test_parity
no_limit_overrides = test_budgets.no_limit_overrides  # default limits

FORECAST = ("get_forecast", {"location": "Chennai", "date": "2026-11-20"})
FLOOD = [("get_past_errors", {"lead_days": 1, "window_days": 7 + i}) for i in range(25)]


def _use(name, args):
    """A tool_use block as the model adapters build it."""
    return {"type": "tool_use", "id": f"t-{name}", "name": name, "input": args}


class _Calls:
    """Fake model that asks for the same tool calls every turn."""

    name = "calls"

    def __init__(self, *calls):
        self.calls = calls

    def respond(self, system, messages, tools):
        """Ask for every call in `calls`, with ids unique to the turn."""
        self.seen = messages
        blocks = [
            {**_use(name, args), "id": f"t{len(messages)}-{i}"}
            for i, (name, args) in enumerate(self.calls)
        ]
        return ModelTurn(blocks, blocks, "tool_use", self.name)


def _agreed_run(make_model, store, question=TOMORROW):
    """Run both engines through test_parity._run; return the raw run.

    _run checks the run_end event, and the two runs must agree, down
    to each tool_call event's (name, kind, ran).
    """
    case = (None, None, make_model, question, None)
    raw, grp = (test_parity._run(e, case, store, tools=True) for e in (raw_loop, graph))
    assert raw == grp
    _, error, ended_by, sequence, counts, tools = raw
    return ended_by, error, sequence, counts, tools


def test_the_cap_allows_20_calls_and_stops_before_the_21st():
    limits, one = guards.Limits(), [_use(*FORECAST)]
    assert guards.check_after_reply(limits, {"tool_calls": 19}, [], one) is None
    kind, error = guards.check_after_reply(limits, {"tool_calls": 20}, [], one)
    assert kind == "tool_cap"
    assert error == "stopped before running 1 more tool call: 20 already made, limit 20"


def test_a_flood_of_25_calls_stops_both_engines_and_none_runs(caplog, store):
    ended_by, error, sequence, counts, _ = _agreed_run(lambda: _Calls(*FLOOD), store)
    assert (ended_by, sequence) == ("tool_cap", [])
    assert counts == {"model_calls": 1, "tool_calls": 0}
    assert error == "stopped before running 25 more tool calls: 0 already made, limit 20"
    warned = [r for r in caplog.records if r.levelname == "WARNING" and "tool_cap" in r.message]
    assert len(warned) == 2  # once a run, on each engine


def test_the_cap_from_env_counts_the_calls_already_made(monkeypatch, store):
    monkeypatch.setenv("AGENT_MAX_TOOL_CALLS", "26")
    ended_by, error, sequence, counts, _ = _agreed_run(lambda: _Calls(*FLOOD), store)
    assert (ended_by, len(sequence), counts["model_calls"]) == ("tool_cap", 25, 2)
    assert "25 already made, limit 26" in error


def test_the_same_arguments_in_another_order_count_as_one_call():
    earlier = [
        {"role": "user", "content": "question"},
        {
            "role": "assistant",
            "content": [_use("get_forecast", dict(reversed(FORECAST[1].items())))],
        },
        {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "t", "content": "{}"}],
        },
    ]
    other = _use("get_forecast", {"location": "Chennai", "date": "2026-11-21"})
    # Earlier in the conversation and earlier in this reply both count.
    calls = [_use(*FORECAST), other, _use(*FORECAST)]
    assert guards.call_counts(earlier, calls) == [2, 1, 3]
    assert guards.call_counts([], [other, _use(*FORECAST)]) == [1, 1]


LOOP = "stopped: get_forecast was asked for 3 times with the same arguments"


def test_the_third_identical_call_stops_after_the_cap_check():
    calls = [_use(*FORECAST)] * 3
    limits = guards.Limits()
    assert guards.check_after_reply(limits, {"tool_calls": 0}, [], calls[:2]) is None
    assert guards.check_after_reply(limits, {"tool_calls": 0}, [], calls) == ("loop", LOOP)
    # Past the cap as well: the cap is the hard limit, so it wins.
    kind, _ = guards.check_after_reply(limits, {"tool_calls": 18}, [], calls)
    assert kind == "tool_cap"


def test_three_identical_calls_in_one_turn_stop_both_engines_before_any_runs(caplog, store):
    ended_by, error, sequence, counts, tools = _agreed_run(lambda: _Calls(*[FORECAST] * 3), store)
    assert (ended_by, error, sequence, tools) == ("loop", LOOP, [], [])
    assert counts == {"model_calls": 1, "tool_calls": 0}
    warned = [r for r in caplog.records if r.levelname == "WARNING" and "loop" in r.message]
    assert len(warned) == 2  # once a run, on each engine


REPEAT = {
    "error": "get_forecast was already called with these arguments; "
    "its result is earlier in this conversation",
    "kind": "repeat",
    "retry": False,
}


def test_the_repeat_error_has_the_tool_error_envelope():
    assert guards.repeat_error("get_forecast") == REPEAT


def test_a_loop_model_gets_repeat_then_both_engines_stop_and_the_tool_ran_once(store):
    models = []
    ended_by, error, sequence, counts, tools = _agreed_run(
        lambda: models.append(_Calls(FORECAST)) or models[-1], store
    )
    assert (ended_by, error, sequence) == ("loop", LOOP, ["get_forecast"])
    assert counts == {"model_calls": 3, "tool_calls": 2}
    assert tools == [("get_forecast", "ok", True), ("get_forecast", "repeat", False)]
    for model in models:  # one per engine
        # The third call saw the tool's result, then the repeat error.
        sent = [b for m in model.seen[2::2] for b in m["content"]]
        assert [b["is_error"] for b in sent] == [False, True]
        assert json.loads(sent[1]["content"]) == REPEAT


def test_two_identical_calls_in_one_turn_run_once_then_loop_on_turn_2(store):
    ended_by, _, sequence, counts, tools = _agreed_run(lambda: _Calls(FORECAST, FORECAST), store)
    assert (ended_by, sequence, counts["model_calls"]) == ("loop", ["get_forecast"], 2)
    assert tools == [("get_forecast", "ok", True), ("get_forecast", "repeat", False)]


FIVE_DAYS = "What will the weather be in Chennai over the next 5 days?"


def test_a_five_day_run_of_15_different_calls_is_unaffected(monkeypatch, store):
    # The largest legitimate run (design 6.3.4): 5 days x 3 tools.
    ended_by, _, sequence, counts, tools = _agreed_run(ScriptedModel, store, FIVE_DAYS)
    assert (ended_by, len(sequence)) == ("answer", 15)
    assert counts == {"model_calls": 3, "tool_calls": 15}
    assert {(kind, ran) for _, kind, ran in tools} == {("ok", True)}
    # One call under it, the cap would stop the same run.
    monkeypatch.setenv("AGENT_MAX_TOOL_CALLS", "14")
    ended_by, error, sequence, _, _ = _agreed_run(ScriptedModel, store, FIVE_DAYS)
    assert (ended_by, len(sequence)) == ("tool_cap", 5)
    assert error == "stopped before running 10 more tool calls: 5 already made, limit 14"
