"""In-memory ReminderLog (tests)."""
from datetime import datetime

from standup_copilot.domain.repositories.reminder_log import ReminderLog


class InMemoryReminderLog(ReminderLog):
    def __init__(self) -> None:
        self._sent: dict[str, datetime] = {}

    def was_sent(self, key: str) -> bool:
        return key in self._sent

    def mark_sent(self, key: str, at: datetime) -> None:
        self._sent.setdefault(key, at)

    def last_sent(self, kind: str) -> datetime | None:
        times = [t for k, t in self._sent.items() if k.startswith(kind + ":")]
        return max(times) if times else None
