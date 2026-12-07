from datetime import UTC, date, datetime, time, timedelta

import pytest

from standup_copilot.data.repositories.in_memory_reminder_log import InMemoryReminderLog
from standup_copilot.domain.entities.reminder import CalendarEvent
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.calendar_source import CalendarSource
from standup_copilot.domain.repositories.notifier import Notifier
from standup_copilot.domain.usecases.send_reminders import (
    RecipientNotAllowed,
    SendBriefs,
    SendDigest,
)

ME = "me@x.com"
WED_0931 = datetime(2026, 12, 2, 9, 31)
NINE_THIRTY = time(9, 30)


class FakeNotifier(Notifier):
    def __init__(self, fail=None):
        self.sent, self.fail = [], fail

    def send(self, to, subject, body):
        if self.fail:
            raise self.fail
        self.sent.append((to, subject, body))


class FakeCalendar(CalendarSource):
    def __init__(self, events):
        self.events, self.asked = events, []

    def upcoming(self, start, end):
        self.asked.append((start, end))
        return [e for e in self.events if start <= e.start < end]


def _item(id=1, owner="Me Person", due="2026-12-01", first=date(2026, 11, 30)):
    return TrackerItem(id=id, type="action", summary=f"item {id}", owner=owner, due_date=due,
                       state="open", first_seen=first, last_seen=first, source_quote="q",
                       meeting_date=first)


def _digest(notifier=None, log=None, items=None):
    return SendDigest(lambda: items if items is not None else {"team-standup": [_item()]},
                      lambda: {}, notifier or FakeNotifier(), log or InMemoryReminderLog(),
                      [ME, "other@x.com"], "http://localhost:8501")


def test_digest_sends_once_a_day_after_the_time():
    notifier, log = FakeNotifier(), InMemoryReminderLog()
    uc = _digest(notifier, log)
    assert uc.execute(ME, ["Me Person"], datetime(2026, 12, 2, 9, 29), NINE_THIRTY) == "not_due"
    assert uc.execute(ME, ["Me Person"], WED_0931, NINE_THIRTY) == "sent"
    assert uc.execute(ME, ["Me Person"], WED_0931 + timedelta(hours=3), NINE_THIRTY) == "already_sent"
    assert len(notifier.sent) == 1
    to, subject, body = notifier.sent[0]
    assert to == ME and "1 overdue" in subject and "item 1" in body


def test_digest_skips_weekends():
    uc = _digest()
    assert uc.execute(ME, ["Me Person"], datetime(2026, 12, 5, 10, 0), NINE_THIRTY) == "weekend"


def test_test_digest_sends_now_and_is_not_recorded():
    notifier, log = FakeNotifier(), InMemoryReminderLog()
    uc = _digest(notifier, log)
    assert uc.execute(ME, ["Me Person"], datetime(2026, 12, 5, 7, 0), NINE_THIRTY, test=True) == "sent"
    assert notifier.sent[0][1].startswith("[test] ")
    assert log.last_sent("digest") is None


def test_new_since_last_digest_day():
    notifier, log = FakeNotifier(), InMemoryReminderLog()
    log.mark_sent("digest:2026-11-30", datetime(2026, 11, 30, 9, 30))
    items = {"m": [_item(1, due=None, first=date(2026, 12, 1)),
                   _item(2, due=None, first=date(2026, 11, 30))]}
    _digest(notifier, log, items).execute(ME, ["Me Person"], WED_0931, NINE_THIRTY)
    assert "item 1" in notifier.sent[0][2] and "item 2" not in notifier.sent[0][2]


@pytest.mark.parametrize("to", ["stranger@evil.com", "", "ME@X.COM.evil"])
def test_digest_only_to_own_addresses(to):
    notifier = FakeNotifier()
    with pytest.raises(RecipientNotAllowed):
        _digest(notifier).execute(to, [], WED_0931, NINE_THIRTY)
    assert notifier.sent == []


def test_failed_send_is_not_recorded():
    log = InMemoryReminderLog()
    with pytest.raises(ConnectionError):
        _digest(FakeNotifier(fail=ConnectionError("smtp down")), log).execute(
            ME, [], WED_0931, NINE_THIRTY)
    assert log.last_sent("digest") is None


def _briefs(events, notifier=None, log=None, tracked=("team-standup",)):
    resolve = {"Team Standup": "team-standup", "Lunch": "lunch"}.get
    return SendBriefs(FakeCalendar(events), lambda t: resolve(t) or "",
                      lambda slug: [_item()] if slug in tracked else None,
                      notifier or FakeNotifier(), log or InMemoryReminderLog(), [ME])


NOW = datetime(2026, 12, 2, 9, 50, tzinfo=UTC)


def test_brief_for_tracked_meeting_starting_soon_once():
    start = NOW + timedelta(minutes=10)
    events = [CalendarEvent("e1", "Team Standup", start), CalendarEvent("e2", "Lunch", start),
              CalendarEvent("e3", "Team Standup", NOW + timedelta(hours=2))]
    notifier, log = FakeNotifier(), InMemoryReminderLog()
    uc = _briefs(events, notifier, log)
    assert uc.execute(ME, ["Me Person"], NOW) == ["Before Team Standup at 10:00 — 1 open items"]
    assert uc.execute(ME, ["Me Person"], NOW + timedelta(minutes=5)) == []
    assert len(notifier.sent) == 1 and "Me Person (you)" in notifier.sent[0][2]


def test_same_meeting_on_two_calendars_briefed_once():
    start = NOW + timedelta(minutes=10)
    events = [CalendarEvent("a", "Team Standup", start), CalendarEvent("b", "Team Standup", start)]
    notifier = FakeNotifier()
    _briefs(events, notifier).execute(ME, [], NOW)
    assert len(notifier.sent) == 1


def test_brief_only_to_own_addresses():
    with pytest.raises(RecipientNotAllowed):
        _briefs([]).execute("someone@else.com", [], NOW)
