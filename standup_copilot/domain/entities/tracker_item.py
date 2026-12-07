"""Persistent tracker entity."""
from datetime import date
from typing import Literal

from pydantic import BaseModel

from standup_copilot.domain.entities.extraction import ItemType


class TrackerItem(BaseModel):
    id: int | None = None
    type: ItemType
    summary: str
    owner: str
    due_date: str | None = None
    state: Literal["open", "resolved", "ignored"]  # ignored: the owner dismissed it
    first_seen: date
    last_seen: date
    source_quote: str
    meeting_date: date
    # How it was closed (done or ignored); empty while open.
    closed_on: date | None = None
    closed_by: Literal["agent", "you"] | None = None
    closed_quote: str = ""  # what was said in the meeting, when the agent closed it
    # The agent thinks it is done, but closing waits for the owner's OK (write guard).
    proposed_close: str = ""  # the words that made the agent think so
    proposed_on: date | None = None  # the meeting where it was said

    @property
    def awaiting_ok(self) -> bool:
        return self.state == "open" and self.proposed_on is not None
