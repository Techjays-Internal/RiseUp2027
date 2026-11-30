"""Port: the owner's upcoming calendar meetings."""
from abc import ABC, abstractmethod
from datetime import datetime

from standup_copilot.domain.entities.reminder import CalendarEvent


class CalendarSource(ABC):
    @abstractmethod
    def upcoming(self, start: datetime, end: datetime) -> list[CalendarEvent]:
        """Timed events (not all-day, not declined) starting in [start, end), by start."""
