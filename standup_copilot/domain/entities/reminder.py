"""Reminder entities: calendar events and the morning digest."""
from dataclasses import dataclass
from datetime import datetime

from standup_copilot.domain.entities.tracker_item import TrackerItem


@dataclass(frozen=True)
class CalendarEvent:
    id: str
    title: str
    start: datetime


@dataclass(frozen=True)
class DigestEntry:
    project: str  # meeting slug
    item: TrackerItem


@dataclass(frozen=True)
class Digest:
    overdue: list[DigestEntry]
    due_today: list[DigestEntry]
    due_soon: list[DigestEntry]  # due by the next working day: the day-before nudge
    stuck: list[DigestEntry]
    new: list[DigestEntry]

    @property
    def is_empty(self) -> bool:
        return not (self.overdue or self.due_today or self.due_soon or self.stuck or self.new)
