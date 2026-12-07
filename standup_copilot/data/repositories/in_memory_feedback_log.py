"""In-memory FeedbackLog (tests)."""
from standup_copilot.domain.entities.feedback import FeedbackEvent
from standup_copilot.domain.repositories.feedback_log import FeedbackLog


class InMemoryFeedbackLog(FeedbackLog):
    def __init__(self) -> None:
        self._events: list[FeedbackEvent] = []

    def record(self, event: FeedbackEvent) -> None:
        self._events.append(event)

    def events(self) -> list[FeedbackEvent]:
        return list(self._events)
