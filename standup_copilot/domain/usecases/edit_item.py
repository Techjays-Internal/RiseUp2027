"""The owner's manual edits to one tracker item: owners, due date, state."""
from collections.abc import Callable
from datetime import date, datetime
from typing import Literal

from standup_copilot.domain.entities.feedback import FeedbackEvent
from standup_copilot.domain.repositories.feedback_log import FeedbackLog
from standup_copilot.domain.repositories.tracker_repository import TrackerReader, TrackerWriter

ItemState = Literal["open", "resolved", "ignored"]
NO_OWNER = "unknown"  # what extraction writes when nobody is named


class EditItem:
    def __init__(self, reader: TrackerReader, writer: TrackerWriter,
                 today: Callable[[], date] = date.today,
                 feedback: FeedbackLog | None = None, meeting: str = "") -> None:
        """``feedback``: every real change is also logged (labels for Week 3 evals)."""
        self._reader, self._writer, self._today = reader, writer, today
        self._feedback, self._meeting = feedback, meeting

    def execute(self, id: int, owners: list[str], due_date: date | None,
                state: ItemState) -> bool:
        """Apply the edit; returns whether anything changed. Raises KeyError for an
        unknown id, ValueError for an unknown state.

        * ``owners`` are trimmed and de-duplicated (case-insensitive); none -> "unknown".
        * ``due_date`` None clears a real date; an item whose due date was already
          unknown keeps its stored value."""
        if state not in ("open", "resolved", "ignored"):
            raise ValueError(f"unknown state '{state}'")
        item = self._reader.get(id)
        if item is None:
            raise KeyError(id)
        names: list[str] = []
        for name in (o.strip() for o in owners):
            if name and name.casefold() not in {n.casefold() for n in names}:
                names.append(name)
        if due_date is not None:
            due = due_date.isoformat()
        else:
            due = item.due_date if item.due_date in (None, "", NO_OWNER) else None
        changes = {"owner": ", ".join(names) or NO_OWNER, "due_date": due, "state": state}
        if state != item.state:  # closing or reopening by hand: record it as yours
            closing = state != "open"
            changes.update(closed_on=self._today() if closing else None,
                           closed_by="you" if closing else None, closed_quote="")
        updated = item.model_copy(update=changes)
        if updated == item:
            return False
        self._writer.save(updated)
        if self._feedback is not None:
            diff = {k: [getattr(item, k), getattr(updated, k)]
                    for k in ("owner", "due_date", "state")
                    if getattr(item, k) != getattr(updated, k)}
            self._feedback.record(FeedbackEvent(
                at=datetime.now(), meeting=self._meeting, item_id=id, action="edit",
                item_type=item.type, summary=item.summary, changes=diff))
        return True
