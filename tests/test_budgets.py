"""Run limits from env, stop kinds, the stop decision, and engine runs."""

from __future__ import annotations

import dataclasses
import time

import pytest

from agent import core, graph, guards, raw_loop
from tests import test_parity
from tests.test_parity import AS_OF, TOMORROW, _Endless, _run

VARS = {
    "AGENT_MAX_TURNS": ("max_turns", "9", 9),
    "AGENT_MAX_TOOL_CALLS": ("max_tool_calls", "30", 30),
    "AGENT_MAX_COST_USD": ("max_cost_usd", "1.25", 1.25),
    "AGENT_MAX_INPUT_TOKENS": ("max_input_tokens", "400000", 400_000),
    "AGENT_MAX_WALL_S": ("max_wall_s", "90.5", 90.5),
    "AGENT_MAX_CONTEXT_CHARS": ("context_cap_chars", "80000", 80_000),
}


@pytest.fixture(autouse=True)
def no_limit_overrides(monkeypatch):
    """Use the default limits, whatever the shell has set."""
    for var in VARS:
        monkeypatch.delenv(var, raising=False)


store = test_parity.store  # one shared file store, as in test_parity


def test_defaults_are_the_designed_limits():
    limits = guards.read_limits()
    assert (limits.max_turns, limits.max_tool_calls) == (6, 20)
    assert (limits.max_cost_usd, limits.max_input_tokens, limits.max_wall_s) == (
        0.50,
        150_000,
        300,
    )
    assert limits.context_cap_chars == 60_000


@pytest.mark.parametrize("var", VARS)
def test_each_env_var_overrides_its_own_limit(monkeypatch, var):
    field, text, value = VARS[var]
    monkeypatch.setenv(var, text)
    limits = guards.read_limits()
    assert getattr(limits, field) == value
    others = {f for f, _, _ in VARS.values()} - {field}
    assert all(getattr(limits, f) == getattr(guards.Limits(), f) for f in others)


@pytest.mark.parametrize(
    ("var", "bad"),
    [
        ("AGENT_MAX_TURNS", "six"),
        ("AGENT_MAX_TURNS", "6.5"),
        ("AGENT_MAX_TOOL_CALLS", "0"),
        ("AGENT_MAX_COST_USD", "-1"),
        ("AGENT_MAX_COST_USD", "nan"),
        ("AGENT_MAX_WALL_S", "inf"),
        ("AGENT_MAX_CONTEXT_CHARS", "60k"),
        ("AGENT_MAX_INPUT_TOKENS", "1" + "0" * 400),  # too big for isfinite
    ],
)
def test_bad_value_is_logged_and_the_default_used(monkeypatch, caplog, var, bad):
    monkeypatch.setenv(var, bad)
    assert guards.read_limits() == guards.Limits()
    assert var in caplog.text


def test_one_set_names_every_stop_kind_and_stop_rejects_a_typo():
    designed = {"answer", "refusal", "bad_answer", "max_tokens", "model_error"}
    designed |= {"internal_error", "turn_cap", "token_cap", "cost_cap", "time_cap"}
    assert designed | {"tool_cap", "loop"} == guards.STOP_KINDS
    assert core._stop("no more time", "time_cap")["ended_by"] == "time_cap"
    with pytest.raises(ValueError, match="time_cpa"):
        core._stop("no more time", "time_cpa")


def _totals(tokens=0, cost=0.0):
    """Run totals the way the tracer keeps them."""
    return {"input_tokens": tokens, "est_cost_usd": cost}


def test_turn_past_the_limit_gives_turn_cap_with_todays_message():
    limits = guards.Limits()
    assert guards.check_before_call(limits, 6, _totals(), 0.0) is None
    assert guards.check_before_call(limits, 7, _totals(), 0.0) == (
        "turn_cap",
        "stopped after 6 model turns without an answer",
    )


def test_100k_tokens_a_call_stops_before_call_3_and_at_sonnet_price_before_4():
    limits, raised = guards.Limits(), guards.Limits(max_input_tokens=10**9)
    assert guards.check_before_call(limits, 2, _totals(100_000), 1.0) is None
    kind, error = guards.check_before_call(limits, 3, _totals(200_000), 1.0)
    assert kind == "token_cap" and "200,000" in error and "150,000" in error
    # Sonnet 5.5 at $2 per million input tokens: $0.20 a call.
    assert guards.check_before_call(raised, 3, _totals(200_000, 0.40), 1.0) is None
    kind, error = guards.check_before_call(raised, 4, _totals(300_000, 0.60), 1.0)
    assert kind == "cost_cap" and "$0.60" in error and "$0.50" in error


def test_limits_stop_at_the_limit_not_only_past_it():
    limits = guards.Limits()
    assert guards.check_before_call(limits, 2, _totals(149_999, 0.49), 299.9) is None
    assert guards.check_before_call(limits, 2, _totals(150_000), 0.0)[0] == "token_cap"
    assert guards.check_before_call(limits, 2, _totals(0, 0.50), 0.0)[0] == "cost_cap"
    kind, error = guards.check_before_call(limits, 2, _totals(), 300.0)
    assert kind == "time_cap" and "300 s" in error


def test_no_cost_estimate_skips_the_cost_check_and_tokens_still_stop():
    limits = guards.Limits(max_cost_usd=0.01)
    assert guards.check_before_call(limits, 2, _totals(1_000, None), 0.0) is None
    assert guards.check_before_call(limits, 3, _totals(150_000, None), 0.0)[0] == "token_cap"


def test_several_limits_hit_give_one_kind_turn_then_token_cost_time():
    limits = guards.Limits()
    all_over = (_totals(10**6, 9.0), 10**4)
    kinds = [
        guards.check_before_call(limits, 7, *all_over)[0],
        guards.check_before_call(limits, 2, *all_over)[0],
        guards.check_before_call(limits, 2, _totals(0, 9.0), 10**4)[0],
        guards.check_before_call(limits, 2, _totals(), 10**4)[0],
    ]
    assert kinds == ["turn_cap", "token_cap", "cost_cap", "time_cap"]
    assert set(kinds) <= guards.STOP_KINDS  # so core._stop accepts each


def test_run_start_records_the_limits_read_once_a_run(monkeypatch, caplog, store):
    monkeypatch.setenv("AGENT_MAX_COST_USD", "1.25")
    monkeypatch.setenv("AGENT_MAX_WALL_S", "soon")
    events = []
    raw_loop.run(TOMORROW, AS_OF, _Endless(), store=store, runs_dir=None, on_event=events.append)
    assert events[0]["event"] == "run_start"
    assert events[0]["limits"] == {**dataclasses.asdict(guards.Limits()), "max_cost_usd": 1.25}
    # Read once, so a bad value warns once, not on each of the 6 calls.
    assert caplog.text.count("AGENT_MAX_WALL_S") == 1


class _Costly(_Endless):
    """Fake Sonnet 5.5 that calls a tool every turn and never answers.

    Each call reports the set input tokens and, when given a clock,
    moves it on 160 s.
    """

    name = "claude-sonnet-5-5"

    def __init__(self, tokens, clock=None):
        self.tokens, self.clock = tokens, clock

    def respond(self, system, messages, tools):
        """Ask for a tool as _Endless does, reporting the set tokens."""
        if self.clock:
            self.clock[0] += 160.0
        turn = super().respond(system, messages, tools)
        return dataclasses.replace(turn, input_tokens=self.tokens)


def _both(make_model, store):
    """Run both engines on one model; check they agree; return the raw run."""
    case = (None, None, make_model, TOMORROW, None)
    raw, grp = (_run(engine, case, store) for engine in (raw_loop, graph))
    assert raw == grp
    _, error, ended_by, _, counts = raw
    return ended_by, counts["model_calls"], error


def test_100k_tokens_a_call_stop_both_engines_at_tokens_then_cost(monkeypatch, caplog, store):
    ended_by, calls, error = _both(lambda: _Costly(100_000), store)
    assert (ended_by, calls) == ("token_cap", 2) and "before model call 3" in error
    warned = [r for r in caplog.records if r.levelname == "WARNING" and "token_cap" in r.message]
    assert len(warned) == 2  # once a run, on each engine
    # Sonnet 5.5 at $2 per million input tokens: $0.20 a call.
    monkeypatch.setenv("AGENT_MAX_INPUT_TOKENS", "1000000000")
    ended_by, calls, error = _both(lambda: _Costly(100_000), store)
    assert (ended_by, calls) == ("cost_cap", 3) and "$0.60" in error


def test_a_fake_clock_past_300_s_stops_both_engines(monkeypatch, store):
    clock = [0.0]
    monkeypatch.setattr(time, "perf_counter", lambda: clock[0])
    ended_by, calls, error = _both(lambda: _Costly(0, clock), store)
    assert (ended_by, calls) == ("time_cap", 2) and "320 s passed" in error


def test_turn_limit_from_env_stops_both_engines_and_sets_recursion(monkeypatch, store):
    seen, build = [], graph.build_graph

    def spy(*args):
        compiled = build(*args)
        invoke = compiled.invoke

        def recorded(state, config):
            seen.append(config["recursion_limit"])
            return invoke(state, config)

        compiled.invoke = recorded
        return compiled

    monkeypatch.setattr(graph, "build_graph", spy)
    # 13 turns take 27 graph steps, past the old recursion limit of 24.
    monkeypatch.setenv("AGENT_MAX_TURNS", "13")
    ended_by, calls, error = _both(_Endless, store)
    assert (ended_by, calls, seen) == ("turn_cap", 13, [52])
    assert error == "stopped after 13 model turns without an answer"
