import json
import logging
from datetime import UTC, datetime, timedelta

import pytest

from forkcast.clock import FakeClock
from forkcast.guardrails import correction_cue, red_flag_cue
from forkcast.ids import user_ref
from forkcast.live import MicMeter
from forkcast.observer import RED_FLAG_PAUSE, SessionObserver
from forkcast.store import Store

USER = "u-0000000000000000000000a5"
NOW = datetime(2026, 12, 5, 13, 0, tzinfo=UTC)


class FakeControl:
    def __init__(self):
        self.to_model = []

    def send_to_model(self, text):
        self.to_model.append(text)

    async def send_to_client(self, msg):  # pragma: no cover - not used by the observer
        pass


class FakeScheduler:
    def __init__(self):
        self.paused = []

    def pause(self, user_id, until):
        self.paused.append((user_id, until))


@pytest.fixture
def env():
    clock = FakeClock(NOW)
    store = Store(":memory:")
    store.create_user(USER, None)
    scheduler = FakeScheduler()
    obs = SessionObserver(USER, "s1", clock=clock, store=store, scheduler=scheduler)
    control = FakeControl()
    yield obs, control, clock, scheduler
    store.close()


def agent_says(text):
    return {"type": "transcript", "role": "agent", "text": text, "final": True}


def user_says(text):
    return {"type": "transcript", "role": "user", "text": text, "final": True}


LOOKUP = {
    "type": "tool",
    "name": "lookup_nutrition",
    "response": {
        "items": [{"food": "dal", "kcal_low": 250, "kcal_high": 340, "source": "fooddata_central"}],
        "plate_kcal_low": 600,
        "plate_kcal_high": 700,
        "confidence": "high",
    },
}


async def test_a_number_with_no_lookup_gets_corrected(env):
    obs, control, _, _ = env
    await obs.on_start(control)
    await obs.on_server_message(agent_says("That's about 900 calories."))
    assert control.to_model == [correction_cue(obs.last_violations)]
    assert obs.stats.summary()["violations"] == {"unsupported_number": 1}


async def test_the_looked_up_range_is_fine_to_say(env):
    obs, control, _, _ = env
    await obs.on_start(control)
    await obs.on_server_message({"type": "tool_call", "name": "lookup_nutrition", "args": {}})
    await obs.on_server_message(LOOKUP)
    await obs.on_server_message(agent_says("About 600 to 700 calories; the dal is 250 to 340."))
    assert control.to_model == []
    assert obs.stats.summary()["lookup_sources"] == {"fooddata_central": 1}


async def test_partial_transcripts_are_not_checked(env):
    obs, control, _, _ = env
    await obs.on_start(control)
    await obs.on_server_message(
        {"type": "transcript", "role": "agent", "text": "That's junk", "final": False}
    )
    assert control.to_model == []


async def test_a_red_flag_stops_food_talk_and_pauses_nudges(env):
    obs, control, _, scheduler = env
    await obs.on_start(control)
    await obs.on_server_message(user_says("I get chest pain after eating"))
    assert control.to_model == [red_flag_cue("chest_pain")]
    assert scheduler.paused == [(USER, NOW + RED_FLAG_PAUSE)]
    assert obs.stats.summary()["red_flags"] == 1  # a count: the kind is health data


async def test_the_session_summary_is_logged_without_words_or_ids(env, caplog):
    obs, control, clock, _ = env
    caplog.set_level(logging.INFO, logger="forkcast.observer")
    await obs.on_start(control)
    await obs.on_server_message({"type": "audio", "data": ""})
    await obs.on_server_message(user_says("I had two boiled eggs"))
    clock.advance(seconds=30)
    await obs.on_end(MicMeter())
    [record] = [r for r in caplog.records if r.getMessage().startswith("session summary")]
    assert '"duration_s"' in record.getMessage()  # readable in the plain-text log too
    assert record.user == user_ref(USER)
    assert record.heard == 1
    assert record.duration_s == pytest.approx(timedelta(seconds=30).total_seconds())
    assert USER not in caplog.text
    assert "boiled eggs" not in caplog.text


async def test_saying_noted_without_saving_gets_a_cue(env):
    obs, control, _, _ = env
    await obs.on_start(control)
    await obs.on_server_message(user_says("I'm allergic to peanuts"))
    await obs.on_server_message(agent_says("Got it, I've noted that!"))
    await obs.on_server_message({"type": "turn_complete"})
    assert len(control.to_model) == 1
    assert "remember" in control.to_model[0]
    assert obs.stats.summary()["violations"] == {"unsaved_memory": 1}


async def test_saying_noted_after_saving_is_fine(env):
    obs, control, _, _ = env
    await obs.on_start(control)
    await obs.on_server_message(user_says("I'm allergic to peanuts"))
    await obs.on_server_message({"type": "tool_call", "name": "update_profile", "args": {}})
    await obs.on_server_message({"type": "tool", "name": "update_profile", "response": {"ok": True}})
    await obs.on_server_message(agent_says("Got it, I've noted that!"))
    await obs.on_server_message({"type": "turn_complete"})
    assert control.to_model == []


async def test_typed_messages_are_checked_for_red_flags(env):
    obs, control, _, scheduler = env
    await obs.on_start(control)
    await obs.on_client_message({"type": "text", "text": "my throat is swelling and I can't breathe"})
    assert len(control.to_model) == 1
    assert control.to_model[0].startswith("[app]")
    assert len(scheduler.paused) == 1


async def test_correction_cues_are_capped_per_session(env):
    from forkcast.observer import MAX_CORRECTIONS

    obs, control, _, _ = env
    await obs.on_start(control)
    for _ in range(MAX_CORRECTIONS + 3):
        await obs.on_server_message(agent_says("That's about 900 calories."))
    assert len(control.to_model) == MAX_CORRECTIONS
    assert obs.stats.summary()["violations"] == {"unsupported_number": MAX_CORRECTIONS + 3}


async def test_red_flag_kinds_never_reach_the_log(env, caplog):
    obs, control, _, _ = env
    caplog.set_level(logging.DEBUG, logger="forkcast.observer")
    await obs.on_start(control)
    await obs.on_server_message(user_says("I get chest pain after eating"))
    await obs.on_end(MicMeter())
    assert "chest" not in caplog.text.lower()
    for record in caplog.records:
        assert "chest" not in json.dumps(vars(record), default=str).lower()


async def test_the_loop_guard_resets_on_each_turn_and_refused_repeats_are_counted(env):
    from forkcast.tools import LoopGuard

    obs, control, _, _ = env
    guard = LoopGuard()
    obs.loop_guard = guard
    await obs.on_start(control)
    plate = {"items": [{"food": "rice", "grams": 150}]}
    assert guard.check("lookup_nutrition", plate) is None
    assert guard.check("lookup_nutrition", plate) is not None
    await obs.on_server_message({"type": "turn_complete"})
    assert guard.check("lookup_nutrition", plate) is None
    await obs.on_server_message(user_says("Can you check the rice again?"))
    assert guard.check("lookup_nutrition", plate) is None
    await obs.on_server_message(
        {"type": "tool", "name": "lookup_nutrition", "response": {"error": "x", "repeated": True}}
    )
    assert obs.stats.summary()["violations"].get("loop") == 1


async def test_a_session_over_budget_says_goodbye_then_ends_cleanly(env):
    from forkcast.budget import BudgetMeter, RunBudget
    from forkcast.live import CLOSE_LIMIT

    obs, control, clock, _ = env
    ended = []
    control.end = ended.append
    obs.budget = BudgetMeter(RunBudget(session_minutes=20), clock)
    await obs.on_start(control)
    await obs.on_client_message({"type": "image", "data": "x"})
    assert control.to_model == [] and ended == []
    clock.advance(minutes=21)
    await obs.on_server_message({"type": "audio", "data": "AAAA"})
    assert len(control.to_model) == 1 and "limit" in control.to_model[0]
    await obs.on_server_message({"type": "audio", "data": "AAAA"})
    assert len(control.to_model) == 1  # the wrap-up cue is sent once
    await obs.on_server_message({"type": "turn_complete"})
    assert ended == []  # that turn was already running when the cue went out
    await obs.on_server_message({"type": "audio", "data": "AAAA"})  # the goodbye
    await obs.on_server_message({"type": "turn_complete"})
    assert ended == [CLOSE_LIMIT]
    assert obs.stats.summary()["violations"].get("budget_minutes") == 1


async def test_a_session_ends_only_after_a_goodbye_was_spoken(env):
    from forkcast.budget import BudgetMeter, RunBudget
    from forkcast.live import CLOSE_LIMIT

    obs, control, clock, _ = env
    ended = []
    control.end = ended.append
    obs.budget = BudgetMeter(RunBudget(session_minutes=20), clock)
    await obs.on_start(control)
    clock.advance(minutes=21)
    await obs.on_client_message({"type": "image", "data": "x"})  # the cap fires while Forkcast is quiet
    assert len(control.to_model) == 1
    await obs.on_server_message({"type": "turn_complete"})  # a turn with nothing said
    assert ended == []
    await obs.on_server_message(
        {"type": "transcript", "role": "agent", "text": "Bye for now!", "final": True}
    )
    await obs.on_server_message({"type": "turn_complete"})
    assert ended == [CLOSE_LIMIT]


async def test_a_session_whose_goodbye_never_comes_ends_after_the_grace_period(env):
    from forkcast.budget import BudgetMeter, RunBudget
    from forkcast.live import CLOSE_LIMIT
    from forkcast.observer import WRAP_UP_GRACE_S

    obs, control, clock, _ = env
    ended = []
    control.end = ended.append
    obs.budget = BudgetMeter(RunBudget(session_minutes=20), clock)
    await obs.on_start(control)
    clock.advance(minutes=21)
    await obs.on_client_message({"type": "image", "data": "x"})
    clock.advance(seconds=WRAP_UP_GRACE_S + 1)
    await obs.on_client_message({"type": "image", "data": "x"})
    assert ended == [CLOSE_LIMIT]


async def test_the_observer_resets_the_tool_budget_each_turn(env):
    from forkcast.budget import BudgetMeter, RunBudget

    obs, control, clock, _ = env
    obs.budget = BudgetMeter(RunBudget(tool_calls_per_turn=1), clock)
    await obs.on_start(control)
    assert obs.budget.tool_call() is None
    assert obs.budget.tool_call() == "turn_tool_calls"
    await obs.on_server_message({"type": "turn_complete"})
    assert obs.budget.tool_call() is None


async def _live_turn(obs, clock):
    await obs.on_server_message(
        {"type": "transcript", "role": "user", "text": "I had two eggs", "final": True}
    )
    clock.advance(seconds=0.6)
    await obs.on_server_message(
        {
            "type": "tool_call",
            "name": "lookup_nutrition",
            "args": {"items": [{"food": "egg, boiled", "grams": 100}]},
        }
    )
    clock.advance(seconds=0.4)
    plate = {"plate_kcal_low": 120, "plate_kcal_high": 160, "confidence": "high", "items": []}
    await obs.on_server_message({"type": "tool", "name": "lookup_nutrition", "response": plate})
    await obs.on_server_message({"type": "audio", "data": "AAAA" * 1000})
    await obs.on_server_message(agent_says("That's about 120 to 160 calories, want me to log it?"))
    clock.advance(seconds=1.0)
    await obs.on_server_message({"type": "turn_complete"})
    await obs.on_end(MicMeter())


async def test_a_live_session_writes_a_per_step_trace_without_words(env, tmp_path):
    from forkcast.budget import BudgetMeter, RunBudget
    from forkcast.trace import Tracer

    obs, control, clock, _ = env
    obs.tracer = Tracer(str(tmp_path / "live.jsonl"), clock=clock)
    obs.budget = BudgetMeter(RunBudget(), clock)
    await obs.on_start(control)
    await _live_turn(obs, clock)
    text = (tmp_path / "live.jsonl").read_text()
    records = [json.loads(line) for line in text.splitlines()]
    assert [r["kind"] for r in records] == ["tool_call", "tool_result", "model_call", "final", "summary"]
    tool_result, model_call = records[1], records[2]
    assert tool_result["name"] == "lookup_nutrition" and tool_result["latency_ms"] == 400.0
    assert model_call["model"] == "gemini-4-live" and model_call["latency_ms"] == 2000.0
    assert (
        model_call["tokens"] is None and model_call["cost_estimated"] is True and model_call["cost_usd"] > 0
    )
    assert records[-1]["tool_calls"] == 1 and records[-1]["cost_usd"] == model_call["cost_usd"]
    assert "egg" not in text and "calories" not in text  # no words unless FORKCAST_LOG_TRANSCRIPTS=1


async def test_with_transcripts_on_the_live_trace_keeps_the_calls_and_words(env, tmp_path):
    from forkcast.trace import Tracer

    obs, control, clock, _ = env
    obs.tracer = Tracer(str(tmp_path / "live.jsonl"), clock=clock, keep_text=True)  # as the server does
    obs.log_transcripts = True
    await obs.on_start(control)
    await _live_turn(obs, clock)
    records = [json.loads(line) for line in (tmp_path / "live.jsonl").read_text().splitlines()]
    assert records[0]["call"].startswith("lookup_nutrition(items=")
    assert records[1]["summary"].startswith("plate 120–160 kcal")
    assert records[3]["text"].startswith("That's about 120 to 160")
    assert records[2]["cost_usd"] is None  # no budget meter, so no estimate


async def test_a_live_turn_records_the_tokens_the_live_api_reported(env, tmp_path):
    from forkcast.trace import Tracer

    obs, control, clock, _ = env
    obs.tracer = Tracer(str(tmp_path / "live.jsonl"), clock=clock)
    await obs.on_start(control)
    await obs.on_server_message({"type": "audio", "data": "AAAA"})
    await obs.on_server_message({"type": "usage", "prompt": 4100, "output": 30, "total": 4130})
    await obs.on_server_message({"type": "usage", "prompt": 5200, "output": 100, "total": 5300})
    await obs.on_server_message({"type": "turn_complete"})
    records = [json.loads(line) for line in (tmp_path / "live.jsonl").read_text().splitlines()]
    model_call = next(r for r in records if r["kind"] == "model_call")
    assert model_call["tokens"] == {"prompt": 5200, "output": 100, "total": 5300}  # the last report


async def test_a_live_turn_records_each_modalitys_tokens_and_their_exact_cost(env, tmp_path):
    from forkcast.trace import Tracer

    obs, control, clock, _ = env
    obs.tracer = Tracer(str(tmp_path / "live.jsonl"), clock=clock)
    await obs.on_start(control)
    by = {"in": {"text": 4000, "audio": 1000, "video": 200}, "out": {"audio": 80}}
    await obs.on_server_message(
        {"type": "usage", "prompt": 5200, "output": 80, "total": 5280, "by_modality": by}
    )
    await obs.on_server_message({"type": "turn_complete"})
    records = [json.loads(line) for line in (tmp_path / "live.jsonl").read_text().splitlines()]
    model_call = next(r for r in records if r["kind"] == "model_call")
    assert model_call["by_modality"] == by
    assert (
        model_call["cost_usd_from_tokens"]
        == (4000 * 0.75 + 1000 * 3.00 + 200 * 1.00 + 80 * 12.00) / 1_000_000
    )
