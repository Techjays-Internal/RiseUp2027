from datetime import UTC, datetime

import pytest

from forkcast.budget import BudgetMeter, RunBudget
from forkcast.clock import FakeClock

T0 = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)


def test_defaults_are_the_agreed_caps():
    b = RunBudget()
    assert (b.tool_calls_per_turn, b.tool_calls_per_session) == (6, 40)
    assert (b.session_minutes, b.session_cost_usd) == (20, 0.25)


def test_tool_calls_are_capped_per_turn_and_per_session():
    meter = BudgetMeter(RunBudget(tool_calls_per_turn=2, tool_calls_per_session=3), FakeClock(T0))
    assert [meter.tool_call() for _ in range(3)] == [None, None, "turn_tool_calls"]
    meter.new_turn()
    assert meter.tool_call() is None  # a refused call doesn't use up the session's calls
    assert meter.session_over() is None
    meter.new_turn()
    assert meter.tool_call() == "session_tool_calls"


def test_a_session_whose_tool_calls_ran_out_is_over():
    meter = BudgetMeter(RunBudget(tool_calls_per_session=1), FakeClock(T0))
    assert meter.tool_call() is None
    assert meter.session_over() is None  # every call so far ran
    assert meter.tool_call() == "session_tool_calls"
    assert meter.session_over() == "tool_calls"


def test_a_session_ends_after_its_minutes():
    clock = FakeClock(T0)
    meter = BudgetMeter(RunBudget(), clock)
    clock.advance(minutes=19)
    assert meter.session_over() is None
    clock.advance(minutes=2)
    assert meter.session_over() == "minutes"


def test_live_cost_counts_listening_speaking_and_camera_minutes():
    clock = FakeClock(T0)
    meter = BudgetMeter(RunBudget(), clock)
    clock.advance(minutes=10)  # the mic streams the whole time: 10 min x $0.005
    meter.agent_audio(12 * 60)  # 12 min of speech: x $0.018
    for _ in range(60):
        meter.frame()  # 1 min of camera at 1 frame a second: x $0.002
    assert meter.cost_usd() == pytest.approx(0.05 + 0.216 + 0.002)
    assert meter.session_over() == "cost"


def test_text_sessions_add_the_cost_of_each_model_call():
    meter = BudgetMeter(RunBudget(session_cost_usd=0.01), FakeClock(T0), live=False)
    meter.add_cost(0.004)
    meter.add_cost(None)  # an unpriced call adds nothing it cannot know
    assert meter.cost_usd() == pytest.approx(0.004) and meter.session_over() is None
    meter.add_cost(0.007)
    assert meter.session_over() == "cost"


def test_caps_can_be_set_from_the_environment(monkeypatch):
    monkeypatch.setenv("FORKCAST_MAX_TOOL_CALLS_PER_TURN", "4")
    monkeypatch.setenv("FORKCAST_MAX_SESSION_MINUTES", "5")
    monkeypatch.setenv("FORKCAST_MAX_SESSION_COST_USD", "0.10")
    b = RunBudget.from_env()
    assert (b.tool_calls_per_turn, b.tool_calls_per_session, b.session_minutes, b.session_cost_usd) == (
        4,
        40,
        5.0,
        0.10,
    )
