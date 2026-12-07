"""The owner's verdicts on what the agent wrote: labels for Week 3 evals."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

FeedbackAction = Literal["accept_close", "reject_close", "edit"]


@dataclass(frozen=True)
class FeedbackEvent:
    at: datetime
    meeting: str  # meeting series slug
    item_id: int
    action: FeedbackAction
    item_type: str
    summary: str
    changes: dict = field(default_factory=dict)  # field -> [before, after] (edits only)
    quote: str = ""  # the agent's words, for accept/reject
