"""Send the morning digest and pre-standup briefs to the owner's own address."""
from collections.abc import Callable, Collection
from datetime import date, datetime, time, timedelta
from typing import Literal

from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.calendar_source import CalendarSource
from standup_copilot.domain.repositories.notifier import Notifier
from standup_copilot.domain.repositories.reminder_log import ReminderLog
from standup_copilot.domain.rules.reminders import build_digest, render_brief, render_digest

DigestOutcome = Literal["sent", "not_due", "already_sent", "weekend"]
BRIEF_LEAD = timedelta(minutes=15)


class RecipientNotAllowed(ValueError):
    """Reminders only ever go to one of the owner's own connected addresses."""


def check_recipient(to: str, own_addresses: Collection[str]) -> str:
    if not to or to.strip().casefold() not in {a.strip().casefold() for a in own_addresses}:
        raise RecipientNotAllowed(
            f"reminders can only be sent to a connected account, not '{to}'")
    return to.strip()


class SendDigest:
    def __init__(
        self,
        load_items: Callable[[], dict[str, list[TrackerItem]]],
        meeting_dates: Callable[[], dict[str, list[date]]],
        notifier: Notifier,
        log: ReminderLog,
        own_addresses: Collection[str],
        page_url: str,
    ) -> None:
        self._load_items, self._meeting_dates = load_items, meeting_dates
        self._notifier, self._log = notifier, log
        self._own, self._page_url = own_addresses, page_url

    def execute(self, to: str, my_names: Collection[str], now: datetime,
                send_after: time, test: bool = False) -> DigestOutcome:
        """Weekdays, once a day at/after ``send_after``. ``test`` sends now, marked as
        a test, without recording it (so the real digest still goes out)."""
        to = check_recipient(to, self._own)
        today = now.date()
        key = f"digest:{today.isoformat()}"
        if not test:
            if today.weekday() >= 5:
                return "weekend"
            if now.time() < send_after:
                return "not_due"
            if self._log.was_sent(key):
                return "already_sent"
        last = self._log.last_sent("digest")
        since = last.date() if last and last.date() < today else today - timedelta(days=1)
        digest = build_digest(self._load_items(), my_names, today, since, self._meeting_dates())
        subject, body = render_digest(digest, today, self._page_url)
        self._notifier.send(to, f"[test] {subject}" if test else subject, body)
        if not test:
            self._log.mark_sent(key, now)
        return "sent"


class SendBriefs:
    def __init__(
        self,
        calendar: CalendarSource,
        resolve_meeting: Callable[[str], str],
        load_project: Callable[[str], list[TrackerItem] | None],
        notifier: Notifier,
        log: ReminderLog,
        own_addresses: Collection[str],
    ) -> None:
        self._calendar, self._resolve, self._load = calendar, resolve_meeting, load_project
        self._notifier, self._log, self._own = notifier, log, own_addresses

    def execute(self, to: str, my_names: Collection[str], now: datetime,
                lead: timedelta = BRIEF_LEAD) -> list[str]:
        """Brief every tracked meeting starting within ``lead``; once per occurrence
        (the same meeting on two calendars is briefed once). Returns the subjects sent."""
        to = check_recipient(to, self._own)
        sent = []
        for event in self._calendar.upcoming(now, now + lead):
            slug = self._resolve(event.title)
            key = f"brief:{slug}:{event.start.isoformat()}"
            if not slug or self._log.was_sent(key):
                continue
            items = self._load(slug)
            if items is None:  # not a meeting we track
                continue
            subject, body = render_brief(slug, items, my_names, event.start)
            self._notifier.send(to, subject, body)
            self._log.mark_sent(key, now)
            sent.append(subject)
        return sent
