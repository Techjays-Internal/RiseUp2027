"""Where the owner's verdicts on agent output are recorded (append-only)."""
from abc import ABC, abstractmethod

from standup_copilot.domain.entities.feedback import FeedbackEvent


class FeedbackLog(ABC):
    @abstractmethod
    def record(self, event: FeedbackEvent) -> None:
        """Append one event."""

    @abstractmethod
    def events(self) -> list[FeedbackEvent]:
        """Every event, oldest first."""
