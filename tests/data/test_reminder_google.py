import base64
from datetime import UTC, datetime, timedelta
from email import message_from_bytes, policy

import pytest

from standup_copilot.data.google.calendar_source import GoogleCalendarSource, MultiCalendarSource
from standup_copilot.data.google.gmail_notifier import GmailNotifier
from standup_copilot.domain.entities.reminder import CalendarEvent
from standup_copilot.domain.repositories.calendar_source import CalendarSource


class _Call:
    def __init__(self, result, log, kwargs):
        self._result, self._log, self._kwargs = result, log, kwargs

    def execute(self, num_retries=0):
        self._log.append({**self._kwargs, "_retries": num_retries})
        if isinstance(self._result, Exception):
            raise self._result
        return self._result


class FakeGmail:
    def __init__(self):
        self.calls = []

    def users(self):
        return self

    def messages(self):
        return self

    def send(self, **kwargs):
        return _Call({"id": "m1"}, self.calls, kwargs)


class FakeCalendarService:
    def __init__(self, result):
        self.result, self.calls = result, []

    def events(self):
        return self

    def list(self, **kwargs):
        return _Call(self.result, self.calls, kwargs)


def test_gmail_notifier_sends_plain_text_as_me():
    gmail = FakeGmail()
    GmailNotifier(gmail, "me@x.com").send("me@x.com", "Hi\r\nBcc: evil@x.com", "Body ✓")
    call = gmail.calls[0]
    assert call["userId"] == "me"
    msg = message_from_bytes(base64.urlsafe_b64decode(call["body"]["raw"]), policy=policy.default)
    assert msg["To"] == "me@x.com" and msg["From"] == "me@x.com"
    assert msg["Subject"] == "Hi Bcc: evil@x.com" and msg["Bcc"] is None
    assert "Body ✓" in msg.get_content()


NOW = datetime(2026, 12, 2, 9, 50, tzinfo=UTC)


def test_calendar_keeps_timed_upcoming_accepted_events():
    service = FakeCalendarService({"items": [
        {"id": "a", "summary": "Team Standup", "start": {"dateTime": "2026-12-02T10:00:00Z"}},
        {"id": "b", "summary": "Holiday", "start": {"date": "2026-12-02"}},
        {"id": "c", "summary": "Declined", "start": {"dateTime": "2026-12-02T10:00:00Z"},
         "attendees": [{"self": True, "responseStatus": "declined"}]},
        {"id": "d", "summary": "Cancelled", "status": "cancelled",
         "start": {"dateTime": "2026-12-02T10:00:00Z"}},
        {"id": "e", "summary": "Already started", "start": {"dateTime": "2026-12-02T09:30:00Z"}},
        {"id": "f", "summary": "IST meeting", "start": {"dateTime": "2026-12-02T15:25:00+05:30"}},
    ]})
    events = GoogleCalendarSource(service).upcoming(NOW, NOW + timedelta(minutes=15))
    assert [e.id for e in events] == ["a", "f"]
    assert events[0] == CalendarEvent("a", "Team Standup", datetime(2026, 12, 2, 10, tzinfo=UTC))
    call = service.calls[0]
    assert call["calendarId"] == "primary" and call["singleEvents"] is True
    assert call["timeMin"] == NOW.isoformat()


def test_calendar_empty_response():
    assert GoogleCalendarSource(FakeCalendarService({})).upcoming(NOW, NOW) == []


class _Src(CalendarSource):
    def __init__(self, events=None, fail=None):
        self.events, self.fail = events or [], fail

    def upcoming(self, start, end):
        if self.fail:
            raise self.fail
        return self.events


def test_multi_calendar_merges_sorted_and_isolates_failures():
    late = CalendarEvent("2", "B", NOW + timedelta(minutes=10))
    early = CalendarEvent("1", "A", NOW + timedelta(minutes=5))
    multi = MultiCalendarSource({"a@x.com": _Src([late]), "b@x.com": _Src(fail=OSError("401")),
                                 "c@x.com": _Src([early])})
    assert [e.id for e in multi.upcoming(NOW, NOW + timedelta(minutes=15))] == ["1", "2"]
    assert multi.errors == {"b@x.com": "401"}
