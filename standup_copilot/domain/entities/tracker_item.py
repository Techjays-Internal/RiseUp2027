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
