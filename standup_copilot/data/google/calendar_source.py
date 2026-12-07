"""CalendarSource over the Google Calendar API (primary calendar), plus a
composite over several accounts where one account's failure is isolated."""
from datetime import datetime

from standup_copilot.data.google.http import execute_read
from standup_copilot.domain.entities.reminder import CalendarEvent
from standup_copilot.domain.repositories.calendar_source import CalendarSource


def _declined(event: dict) -> bool:
    return any(a.get("self") and a.get("responseStatus") == "declined"
               for a in event.get("attendees", []))


class GoogleCalendarSource(CalendarSource):
    def __init__(self, calendar_service) -> None:
        self._calendar = calendar_service

    def upcoming(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        """``start``/``end`` must be timezone-aware (Calendar needs RFC 3339 offsets)."""
        response = execute_read(self._calendar.events().list(
            calendarId="primary", timeMin=start.isoformat(), timeMax=end.isoformat(),
            singleEvents=True, orderBy="startTime", maxResults=50))
        events = []
        for raw in response.get("items", []):
            when = (raw.get("start") or {}).get("dateTime")  # all-day events have only "date"
            if not when or raw.get("status") == "cancelled" or _declined(raw):
                continue
            begins = datetime.fromisoformat(when.replace("Z", "+00:00"))
            if start <= begins < end:  # the API also returns events already in progress
                events.append(CalendarEvent(raw.get("id", ""), raw.get("summary", ""), begins))
        return events


class MultiCalendarSource(CalendarSource):
    """Events from every account; an account that fails is skipped and its error
    kept in ``errors`` (one broken sign-in must not stop the others' briefs)."""

    def __init__(self, sources: dict[str, CalendarSource]) -> None:
        self._sources = sources
        self.errors: dict[str, str] = {}

    def upcoming(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        events = []
        for name, source in self._sources.items():
            try:
                events += source.upcoming(start, end)
            except Exception as e:  # isolate per account
                self.errors[name] = str(e)
        return sorted(events, key=lambda e: e.start)
