"""Port: which reminders were already sent, so reruns never send twice."""
from abc import ABC, abstractmethod
from datetime import datetime


class ReminderLog(ABC):
    @abstractmethod
    def was_sent(self, key: str) -> bool: ...

    @abstractmethod
    def mark_sent(self, key: str, at: datetime) -> None:
        """Record a send; marking a key again keeps the first time."""

    @abstractmethod
    def last_sent(self, kind: str) -> datetime | None:
        """Latest send time among keys starting with ``kind + ":"``."""
