"""The proactive engine: plain rules decide when to nudge, a governor keeps it rare.

Rules decide, the model only words: whether to nudge is decided here, in code, from a
snapshot of the store. Silence is the default; every nudge must earn its interruption.

Rules (blueprint 7.2), each with an idempotency key the store keeps unique per user:
    checkin   MEAL_CHECKIN_AFTER after the last meal, until MEAL_CHECKIN_UNTIL
              key checkin:{meal date}:{HHMM}
    meal_gap  more than MEAL_GAP since the later of the last meal and wake time, quiet in
              the last MEAL_GAP_QUIET_BEFORE_SLEEP; key meal_gap:{day}:{HHMM of meal or "wake"}
    water     a glass behind pace (goal x (t - wake) / (sleep - wake)) and nothing logged
              for WATER_DRY_SPELL (counted from wake when nothing is logged), quiet in the
              last WATER_QUIET_BEFORE_SLEEP; key water:{day}:{start hour of the 2-hour block}
Governor (blueprint 7.3): quiet outside wake to sleep, at most MAX_PER_DAY a day and
MAX_WATER_PER_DAY water nudges, one per key, none within MIN_SPACING of the last. At most one
nudge comes out of a check, picked in the order above, so two can never land together.

{day} is the date the waking day started, so a day that ends after midnight keeps its date.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, time, timedelta, tzinfo

from forkcast.clock import Clock
from forkcast.ids import user_ref

log = logging.getLogger(__name__)

# Profile defaults, the same as the store's get_profile.
DEFAULT_WAKE = time(7, 0)
DEFAULT_SLEEP = time(23, 0)
DEFAULT_WATER_GOAL_ML = 2000

GLASS_ML = 250
MEAL_GAP = timedelta(hours=5)
MEAL_GAP_QUIET_BEFORE_SLEEP = timedelta(hours=1)
MEAL_CHECKIN_AFTER = timedelta(minutes=90)
MEAL_CHECKIN_UNTIL = timedelta(hours=3)  # later than this, asking about the meal is stale
WATER_DRY_SPELL = timedelta(hours=2)
WATER_QUIET_BEFORE_SLEEP = timedelta(hours=1)  # no "drink up" just before bed

MAX_PER_DAY = 6
MAX_WATER_PER_DAY = 3
MIN_SPACING = timedelta(minutes=45)

ACTIONS = {
    "checkin": ("fine", "bloated", "tired", "dismiss"),
    "meal_gap": ("log_meal", "dismiss"),
    "water": ("log_water", "dismiss"),
}


@dataclass(frozen=True)
class Nudge:
    kind: str
    key: str
    text: str
    actions: tuple[str, ...]


def _clock_time(value, default: time) -> time:
    try:
        return time.fromisoformat(str(value)) if value else default
    except ValueError:
        return default


def _local(value, tz: tzinfo | None) -> datetime | None:
    """A datetime (or ISO string) in the snapshot, in the same zone as now."""
    if value is None:
        return None
    if not isinstance(value, datetime):
        try:
            value = datetime.fromisoformat(str(value))
        except ValueError:
            return None
    return value.replace(tzinfo=tz) if value.tzinfo is None else value.astimezone(tz)


def _waking_day(now: datetime, wake: time, sleep: time) -> tuple[datetime, datetime] | None:
    """The (wake, sleep) span that contains now, or None during quiet hours."""
    for days_back in (0, 1):
        day = now.date() - timedelta(days=days_back)
        start = datetime.combine(day, wake, tzinfo=now.tzinfo)
        end = datetime.combine(day, sleep, tzinfo=now.tzinfo)
        if end <= start:
            end += timedelta(days=1)  # sleep time is after midnight
        if start <= now < end:
            return start, end
    return None


def _checkin(last_meal: datetime | None, now: datetime) -> Nudge | None:
    if last_meal is None or not MEAL_CHECKIN_AFTER <= now - last_meal < MEAL_CHECKIN_UNTIL:
        return None
    return Nudge(
        "checkin",
        f"checkin:{last_meal.date().isoformat()}:{last_meal:%H%M}",
        "How are you feeling after your meal?",
        ACTIONS["checkin"],
    )


def _meal_gap(last_meal: datetime | None, start: datetime, end: datetime, now: datetime) -> Nudge | None:
    after_meal = last_meal is not None and last_meal > start
    since = max(last_meal, start) if last_meal else start  # the later of last meal and wake
    if now - since <= MEAL_GAP or end - now <= MEAL_GAP_QUIET_BEFORE_SLEEP:
        return None
    day = start.date().isoformat()
    if after_meal:
        hours = int((now - since).total_seconds() // 3600)
        return Nudge(
            "meal_gap",
            f"meal_gap:{day}:{since:%H%M}",
            f"It's been about {hours} hours since your last meal. Time for a bite?",
            ACTIONS["meal_gap"],
        )
    return Nudge(
        "meal_gap",
        f"meal_gap:{day}:wake",
        "No meal logged yet today. Time for a bite, or shall I log what you had?",
        ACTIONS["meal_gap"],
    )


def _water(
    goal: int, drunk: int, last_water: datetime | None, start: datetime, end: datetime, now: datetime
) -> Nudge | None:
    if end - now <= WATER_QUIET_BEFORE_SLEEP:
        return None
    expected = goal * ((now - start) / (end - start))
    dry_since = max(last_water, start) if last_water else start
    if expected - drunk < GLASS_ML or now - dry_since < WATER_DRY_SPELL:
        return None
    if drunk > 0:
        text = f"Time for a glass of water? You've had {drunk:,} of your {goal:,} ml today."
    else:
        text = f"Time for a first glass of water? Your goal today is {goal:,} ml."
    block = now.hour - now.hour % 2
    return Nudge("water", f"water:{start.date().isoformat()}:{block:02d}", text, ACTIONS["water"])


def due_nudges(snapshot: dict, now: datetime) -> list[Nudge]:
    """The nudge to send now (a list of at most one), after the governor; [] for silence."""
    profile = snapshot.get("profile") or {}
    span = _waking_day(
        now,
        _clock_time(profile.get("wake_time"), DEFAULT_WAKE),
        _clock_time(profile.get("sleep_time"), DEFAULT_SLEEP),
    )
    if span is None:
        return []
    start, end = span

    sent = snapshot.get("nudges_today") or []
    if len(sent) >= MAX_PER_DAY:
        return []
    sent_at = [t for t in (_local(n.get("created_at"), now.tzinfo) for n in sent) if t is not None]
    if any(now - t < MIN_SPACING for t in sent_at):
        return []
    sent_keys = {n.get("key") for n in sent}
    water_sent = sum(1 for n in sent if n.get("kind") == "water")

    last_meal = _local(snapshot.get("last_meal_at"), now.tzinfo)
    water = None
    if water_sent < MAX_WATER_PER_DAY:
        goal = profile.get("water_goal_ml")
        water = _water(
            goal if isinstance(goal, int) and goal > 0 else DEFAULT_WATER_GOAL_ML,
            int(snapshot.get("water_ml_today") or 0),
            _local(snapshot.get("last_water_at"), now.tzinfo),
            start,
            end,
            now,
        )
    for nudge in (_checkin(last_meal, now), _meal_gap(last_meal, start, end, now), water):
        if nudge is not None and nudge.key not in sent_keys:
            return [nudge]
    return []


class NudgeScheduler:
    """Checks every known user every interval_s seconds and stores the nudges that are due.

    Ticks are idempotent: the store refuses a key it already has, and the governor sees
    every nudge stored earlier today, so a late or repeated tick adds nothing.
    """

    def __init__(self, store, clock: Clock, interval_s: float = 300):
        self.store = store
        self.clock = clock
        self.interval_s = interval_s
        self._paused: dict[str, datetime] = {}

    def pause(self, user_id: str, until: datetime) -> None:
        """No nudges for this user until `until` (e.g. after a red flag)."""
        self._paused[user_id] = until

    async def tick(self) -> int:
        now = self.clock.now()
        stored = 0
        for user_id in self.store.known_users():
            if user_id in self._paused:
                if now < self._paused[user_id]:
                    continue
                del self._paused[user_id]
            try:
                for nudge in due_nudges(self.store.nudge_snapshot(user_id, now), now):
                    nudge_id = self.store.add_nudge(
                        user_id, nudge.kind, nudge.key, nudge.text, list(nudge.actions), now
                    )
                    if nudge_id is not None:
                        stored += 1
                        log.info(
                            "nudge queued",
                            extra={"user": user_ref(user_id), "kind": nudge.kind, "key": nudge.key},
                        )
            except Exception:
                log.exception("nudge check failed for user %s", user_ref(user_id))
        return stored

    async def run(self) -> None:
        """Tick, then sleep, until cancelled. A failed tick is logged and the loop goes on."""
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("nudge tick failed")
            await asyncio.sleep(self.interval_s)
