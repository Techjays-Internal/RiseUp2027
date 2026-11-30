"""Entities produced by extracting a standup transcript."""
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

ItemType = Literal["action", "blocker", "decision", "risk"]
Status = Literal["new", "update", "resolved"]

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ExtractedItem(BaseModel):
    type: ItemType
    summary: str = Field(min_length=1)
    owner: str = "unknown"
    due_date: str | None = None
    source_quote: str = Field(min_length=1)
    status: Status = "new"
    tracker_id: int | None = None

    @model_validator(mode="after")
    def _check_rules(self) -> "ExtractedItem":
        if self.type == "action":
            if self.due_date is None:
                self.due_date = "unknown"
            elif self.due_date != "unknown":
                if not _ISO_DATE.match(self.due_date):
                    raise ValueError("due_date must be YYYY-MM-DD or 'unknown'")
                date.fromisoformat(self.due_date)
        elif self.due_date is not None:
            raise ValueError("due_date must be None unless type is 'action'")

        if self.status == "new" and self.tracker_id is not None:
            raise ValueError("tracker_id must be None when status is 'new'")
        if self.status != "new" and self.tracker_id is None:
            raise ValueError("tracker_id is required when status is not 'new'")
        return self


class Extraction(BaseModel):
    meeting_date: date
    items: list[ExtractedItem]
