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
