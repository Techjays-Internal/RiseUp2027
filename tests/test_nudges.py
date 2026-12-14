import asyncio
import logging
from datetime import UTC, datetime, timedelta, timezone
from itertools import pairwise

import pytest

from forkcast.clock import FakeClock
from forkcast.guardrails import check_agent_text
from forkcast.ids import user_ref
from forkcast.nudges import Nudge, NudgeScheduler, due_nudges

TZ = timezone(timedelta(hours=5, minutes=30))  # not UTC, so time-zone slips show
PROFILE = {
    "name": None,
    "water_goal_ml": 2000,
    "wake_time": "07:00",
    "sleep_time": "23:00",
    "diet": None,
    "allergies": None,
}


def at(h, m=0, d=5):
    return datetime(2026, 12, d, h, m, tzinfo=TZ)


def snap(
    profile=None,
    last_meal_at=None,
    meals_today=0,
    water_ml_today=2000,  # on pace by default, so water stays quiet unless a test wants it
    last_water_at=None,
    nudges_today=(),
):
    return {
        "profile": {**PROFILE, **(profile or {})},
        "last_meal_at": last_meal_at,
        "meals_today": meals_today,
        "water_ml_today": water_ml_today,
        "last_water_at": last_water_at,
        "nudges_today": list(nudges_today),
    }


def fed(now):
    """A meal 3.5 h before now: its check-in has expired and no meal gap is due yet."""
    return {"last_meal_at": now - timedelta(hours=3, minutes=30), "meals_today": 2}


def sent(kind, key, created_at):
    return {"kind": kind, "key": key, "created_at": created_at}


def kinds(nudges):
    return [n.kind for n in nudges]


# --- meal gap ---------------------------------------------------------------------------


def test_meal_gap_since_wake_fires_only_after_five_hours():
    assert due_nudges(snap(), at(12, 0)) == []
    [n] = due_nudges(snap(), at(12, 1))
    assert n.kind == "meal_gap"
    assert n.key == "meal_gap:2026-12-05:wake"
    assert n.actions == ("log_meal", "dismiss")


def test_meal_gap_since_the_last_meal():
    s = snap(last_meal_at=at(8, 0), meals_today=1)
    assert due_nudges(s, at(13, 0)) == []
    [n] = due_nudges(s, at(13, 1))
    assert (n.kind, n.key) == ("meal_gap", "meal_gap:2026-12-05:0800")
    assert "5 hours" in n.text


def test_meal_gap_key_uses_local_time_when_the_meal_time_is_utc():
    s = snap(last_meal_at=at(8, 0).astimezone(UTC), meals_today=1)
    assert due_nudges(s, at(13, 1))[0].key == "meal_gap:2026-12-05:0800"


def test_a_meal_before_wake_or_yesterday_counts_from_wake():
    for last in (at(20, 0, d=4), at(6, 0)):
        [n] = due_nudges(snap(last_meal_at=last), at(12, 1))
        assert n.key == "meal_gap:2026-12-05:wake"


def test_meal_gap_is_quiet_in_the_last_hour_before_sleep():
    s = snap(last_meal_at=at(16, 0), meals_today=2)
    assert kinds(due_nudges(s, at(21, 59))) == ["meal_gap"]
    assert due_nudges(s, at(22, 0)) == []


def test_meal_gap_is_sent_once_per_key():
    s = snap(nudges_today=[sent("meal_gap", "meal_gap:2026-12-05:wake", at(12, 1))])
    assert due_nudges(s, at(16, 0)) == []


# --- after-meal check-in -------------------------------------------------------------------


def test_checkin_ninety_minutes_after_a_meal():
    s = snap(last_meal_at=at(12, 0), meals_today=2)
    assert due_nudges(s, at(13, 29)) == []
    [n] = due_nudges(s, at(13, 30))
    assert (n.kind, n.key) == ("checkin", "checkin:2026-12-05:1200")
    assert n.actions == ("fine", "bloated", "tired", "dismiss")


def test_checkin_expires_three_hours_after_the_meal():
    s = snap(last_meal_at=at(12, 0), meals_today=2)
    assert kinds(due_nudges(s, at(14, 59))) == ["checkin"]
    assert due_nudges(s, at(15, 0)) == []


def test_checkin_is_sent_once_per_meal():
    s = snap(
        last_meal_at=at(12, 0),
        meals_today=2,
        nudges_today=[sent("checkin", "checkin:2026-12-05:1200", at(13, 30))],
    )
    assert due_nudges(s, at(14, 30)) == []


# --- water pace --------------------------------------------------------------------------------


def test_water_fires_one_glass_behind_pace():
    # 2000 ml over 07:00-23:00 is 125 ml an hour: one 250 ml glass behind at 09:00.
    s = snap(water_ml_today=0)
    assert due_nudges(s, at(8, 59)) == []
    [n] = due_nudges(s, at(9, 0))
    assert (n.kind, n.key) == ("water", "water:2026-12-05:08")
    assert n.actions == ("log_water", "dismiss")
    assert "2,000 ml" in n.text


def test_water_waits_two_hours_after_the_last_glass():
    s = snap(water_ml_today=500, last_water_at=at(13, 1), **fed(at(15, 0)))
    assert due_nudges(s, at(15, 0)) == []
    s = snap(water_ml_today=500, last_water_at=at(13, 0), **fed(at(15, 0)))
    [n] = due_nudges(s, at(15, 0))
    assert n.kind == "water"
    assert "500 of your 2,000 ml" in n.text


def test_water_is_quiet_when_on_pace():
    # expected 1000 ml at 15:00; 800 ml is less than a glass behind
    assert due_nudges(snap(water_ml_today=800, last_water_at=at(9, 0), **fed(at(15, 0))), at(15, 0)) == []


def test_water_waits_two_hours_after_wake_even_with_a_big_goal():
    s = snap(profile={"water_goal_ml": 4000}, water_ml_today=0)
    assert due_nudges(s, at(8, 59)) == []  # already 500 ml behind, but only just up
    assert kinds(due_nudges(s, at(9, 0))) == ["water"]


def test_water_is_quiet_in_the_last_hour_before_sleep():
    s = snap(water_ml_today=1000, last_water_at=at(15, 0), **fed(at(21, 59)))
    assert kinds(due_nudges(s, at(21, 59))) == ["water"]
    assert due_nudges(s, at(22, 1)) == []


def test_water_has_its_own_daily_cap_of_three():
    earlier = [sent("water", f"water:2026-12-05:{h:02d}", at(h, 0)) for h in (8, 10, 12)]
    s = snap(water_ml_today=0, nudges_today=earlier, **fed(at(15, 0)))
    assert due_nudges(s, at(15, 0)) == []
    s = snap(water_ml_today=0, nudges_today=earlier[:2], **fed(at(15, 0)))
    assert kinds(due_nudges(s, at(15, 0))) == ["water"]


def test_water_is_sent_once_per_two_hour_block():
    s = snap(
        water_ml_today=0,
        nudges_today=[sent("water", "water:2026-12-05:14", at(14, 0))],
        last_meal_at=at(12, 30),  # check-in over by 15:30, no meal gap before 17:30
    )
    assert due_nudges(s, at(15, 30)) == []
    assert due_nudges(s, at(16, 0))[0].key == "water:2026-12-05:16"


# --- profile defaults ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "profile",
    [
        {},
        {"water_goal_ml": None, "wake_time": None, "sleep_time": None},
        {"water_goal_ml": 0, "wake_time": "7am", "sleep_time": "late"},
    ],
)
def test_empty_or_bad_profile_values_fall_back_to_defaults(profile):
    s = {**snap(water_ml_today=0), "profile": profile}
    assert due_nudges(s, at(6, 59)) == []  # before the default wake time
    [n] = due_nudges(s, at(9, 0))
    assert n.kind == "water" and "2,000 ml" in n.text


def test_missing_profile_and_counts_use_defaults():
    [n] = due_nudges({}, at(12, 1))
    assert n.kind == "meal_gap"


# --- governor ------------------------------------------------------------------------------------


def test_quiet_before_wake_and_from_sleep_time():
    s = snap(last_meal_at=at(5, 15))  # a check-in would be due
    assert due_nudges(s, at(6, 59)) == []
    assert kinds(due_nudges(s, at(7, 0))) == ["checkin"]
    s = snap(last_meal_at=at(21, 20))
    assert kinds(due_nudges(s, at(22, 59))) == ["checkin"]
    assert due_nudges(s, at(23, 0)) == []


def test_waking_day_that_ends_after_midnight():
    profile = {"wake_time": "09:00", "sleep_time": "01:00"}
    s = snap(profile=profile, last_meal_at=at(22, 50))
    assert kinds(due_nudges(s, at(0, 30, d=6))) == ["checkin"]
    assert due_nudges(s, at(1, 0, d=6)) == []
    assert due_nudges(s, at(8, 59, d=6)) == []
    [n] = due_nudges(snap(profile=profile), at(14, 1, d=6))
    assert n.key == "meal_gap:2026-12-06:wake"


def test_daily_cap_of_six():
    earlier = [sent("checkin", f"checkin:x{i}", at(7, 0)) for i in range(6)]
    assert due_nudges(snap(nudges_today=earlier), at(12, 1)) == []
    assert kinds(due_nudges(snap(nudges_today=earlier[:5]), at(12, 1))) == ["meal_gap"]


def test_no_two_nudges_within_45_minutes():
    recent = [sent("water", "water:2026-12-05:10", at(11, 17))]
    assert due_nudges(snap(nudges_today=recent), at(12, 1)) == []
    recent = [sent("water", "water:2026-12-05:10", at(11, 16))]
    assert kinds(due_nudges(snap(nudges_today=recent), at(12, 1))) == ["meal_gap"]


def test_created_at_may_be_an_iso_string():
    recent = [sent("water", "water:2026-12-05:10", at(11, 30).isoformat())]
    assert due_nudges(snap(nudges_today=recent), at(12, 1)) == []


def test_one_nudge_at_a_time_check_in_first():
    s = snap(last_meal_at=at(10, 0), meals_today=1, water_ml_today=0)
    assert kinds(due_nudges(s, at(11, 30))) == ["checkin"]


def test_meal_gap_before_water():
    assert kinds(due_nudges(snap(water_ml_today=0), at(12, 1))) == ["meal_gap"]


def test_a_rule_already_sent_lets_the_next_one_through():
    s = snap(
        last_meal_at=at(10, 0),
        meals_today=1,
        water_ml_today=0,
        nudges_today=[sent("checkin", "checkin:2026-12-05:1000", at(10, 40))],
    )
    assert kinds(due_nudges(s, at(11, 30))) == ["water"]


# --- wording ---------------------------------------------------------------------------------------


def every_nudge():
    yield from due_nudges(snap(), at(12, 1))
    yield from due_nudges(snap(last_meal_at=at(8, 0)), at(14, 0))
    yield from due_nudges(snap(last_meal_at=at(12, 0)), at(13, 30))
    yield from due_nudges(snap(water_ml_today=0), at(9, 0))
    yield from due_nudges(snap(water_ml_today=500, last_water_at=at(12, 0), **fed(at(15, 0))), at(15, 0))


def test_every_rule_produces_a_nudge_in_the_wording_check():
    assert sorted(kinds(every_nudge())) == ["checkin", "meal_gap", "meal_gap", "water", "water"]


@pytest.mark.parametrize("nudge", list(every_nudge()), ids=lambda n: n.key)
def test_nudge_text_is_short_warm_and_not_advice(nudge):
    assert isinstance(nudge, Nudge)
    assert len(nudge.text) <= 100
    assert check_agent_text(nudge.text, None) == []
    assert "dismiss" in nudge.actions


# --- scheduler ---------------------------------------------------------------------------------------


class FakeStore:
    """Exactly the Store's nudge methods (the uplift plan's Store contract), in memory."""

    def __init__(self, profiles):
        self.profiles = profiles
        self.meals: dict[str, list[datetime]] = {u: [] for u in profiles}
        self.water: dict[str, list[tuple[datetime, int]]] = {u: [] for u in profiles}
        self.nudges: list[dict] = []
        self.known_users_calls = 0

    def known_users(self):
        self.known_users_calls += 1
        return list(self.profiles)

    def nudge_snapshot(self, user_id, now):
        today = now.date()
        meals = [m for m in self.meals[user_id] if m <= now]
        water = [(t, ml) for t, ml in self.water[user_id] if t.date() == today]
        return {
            "profile": {**PROFILE, **self.profiles[user_id]},
            "last_meal_at": max(meals, default=None),
            "meals_today": sum(1 for m in meals if m.date() == today),
            "water_ml_today": sum(ml for _, ml in water),
            "last_water_at": max((t for t, _ in water), default=None),
            "nudges_today": [
                {"kind": n["kind"], "key": n["key"], "created_at": n["at"]}
                for n in self.nudges
                if n["user_id"] == user_id and n["at"].date() == today
            ],
        }

    def add_nudge(self, user_id, kind, key, text, actions, at):
        if any(n["user_id"] == user_id and n["key"] == key for n in self.nudges):
            return None
        self.nudges.append(
            {
                "id": len(self.nudges) + 1,
                "user_id": user_id,
                "kind": kind,
                "key": key,
                "text": text,
                "actions": actions,
                "at": at,
                "answer": None,
            }
        )
        return len(self.nudges)

    def pending_nudges(self, user_id):
        return [n for n in self.nudges if n["user_id"] == user_id and n["answer"] is None]

    def answer_nudge(self, user_id, nudge_id, action, at):
        for n in self.pending_nudges(user_id):
            if n["id"] == nudge_id:
                n["answer"] = action
                return True
        return False


@pytest.fixture
def clock():
    return FakeClock(at(9, 0))


@pytest.fixture
def store(clock):
    s = FakeStore({"ana": {}, "ben": {}})
    s.water["ben"].append((at(8, 30), 500))  # ben is on pace at 09:00
    return s


async def test_tick_stores_due_nudges_for_every_known_user(store, clock):
    sched = NudgeScheduler(store, clock)
    assert await sched.tick() == 1
    [n] = store.pending_nudges("ana")
    assert (n["kind"], n["key"]) == ("water", "water:2026-12-05:08")
    assert n["actions"] == ["log_water", "dismiss"]
    assert n["at"] == at(9, 0)
    assert store.pending_nudges("ben") == []


async def test_ticks_are_idempotent(store, clock):
    sched = NudgeScheduler(store, clock)
    assert await sched.tick() == 1
    assert await sched.tick() == 0
    clock.advance(minutes=5)
    assert await sched.tick() == 0
    assert len(store.nudges) == 1


async def test_a_day_of_ticks_stays_inside_the_governor(store, clock):
    sched = NudgeScheduler(store, clock)
    clock.set(at(6, 0))
    while clock.now() < at(6, 0, d=6):
        await sched.tick()
        clock.advance(minutes=5)
    for user in ("ana", "ben"):
        times = sorted(n["at"] for n in store.nudges if n["user_id"] == user)
        assert 0 < len(times) <= 6
        assert all(b - a >= timedelta(minutes=45) for a, b in pairwise(times))
        assert all(at(7, 0) <= t < at(23, 0) for t in times)
        water = [n for n in store.nudges if n["user_id"] == user and n["kind"] == "water"]
        assert len(water) <= 3


async def test_a_key_the_store_already_has_is_not_counted(store, clock):
    store.add_nudge("ana", "water", "water:2026-12-05:08", "x", ["dismiss"], at(8, 0))
    store.nudges[0]["at"] = at(8, 0, d=4)  # stored, but not in today's snapshot
    assert await NudgeScheduler(store, clock).tick() == 0


async def test_one_failing_user_does_not_stop_the_others(store, clock, caplog):
    original = store.nudge_snapshot

    def snapshot(user_id, now):
        if user_id == "ben":
            raise RuntimeError("database is locked")
        return original(user_id, now)

    store.profiles = {"ben": {}, "ana": {}}
    store.nudge_snapshot = snapshot
    with caplog.at_level(logging.ERROR, logger="forkcast.nudges"):
        assert await NudgeScheduler(store, clock).tick() == 1
    assert len(store.pending_nudges("ana")) == 1
    assert user_ref("ben") in caplog.text  # a fingerprint, never the id
    assert "ben" not in caplog.text


async def test_paused_users_get_no_nudges_until_the_pause_ends(store, clock):
    sched = NudgeScheduler(store, clock)
    sched.pause("ana", until=at(10, 0))
    assert await sched.tick() == 0
    clock.set(at(10, 0))
    assert await sched.tick() == 1


async def test_run_ticks_until_cancelled(store, clock):
    sched = NudgeScheduler(store, clock, interval_s=0)
    task = asyncio.create_task(sched.run())
    for _ in range(10):
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert store.known_users_calls >= 2


async def test_run_keeps_going_after_a_failed_tick(store, clock):
    calls = []

    def known_users():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database is locked")
        return ["ana"]

    store.known_users = known_users
    task = asyncio.create_task(NudgeScheduler(store, clock, interval_s=0).run())
    for _ in range(10):
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert len(calls) >= 2
    assert len(store.pending_nudges("ana")) == 1
