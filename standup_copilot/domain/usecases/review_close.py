"""The owner answers an agent's "this is done" proposal: confirm or keep open."""
from collections.abc import Callable
from datetime import datetime

from standup_copilot.domain.entities.feedback import FeedbackEvent
from standup_copilot.domain.repositories.feedback_log import FeedbackLog
from standup_copilot.domain.repositories.tracker_repository import TrackerReader, TrackerWriter
from standup_copilot.domain.rules.reconcile import accept_close, reject_close


class ReviewClose:
    def __init__(self, meeting: str, reader: TrackerReader, writer: TrackerWriter,
                 feedback: FeedbackLog, now: Callable[[], datetime] = datetime.now) -> None:
        self._meeting, self._reader, self._writer = meeting, reader, writer
        self._feedback, self._now = feedback, now

    def execute(self, item_id: int, accept: bool) -> None:
        """Raises KeyError for an unknown id, ValueError when nothing awaits an OK."""
        item = self._reader.get(item_id)
        if item is None:
            raise KeyError(item_id)
        if not item.awaiting_ok:
            raise ValueError(f"item {item_id} has no close waiting for your OK")
        self._writer.save(accept_close(item) if accept else reject_close(item))
        self._feedback.record(FeedbackEvent(
            at=self._now(), meeting=self._meeting, item_id=item_id,
            action="accept_close" if accept else "reject_close",
            item_type=item.type, summary=item.summary, quote=item.proposed_close))
