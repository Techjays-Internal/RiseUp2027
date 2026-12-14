"""The pre-standup brief: a few cited flags worth raising before the next standup.

A flag is a pattern across meetings (a date that moved, a decision that was
reversed, work nobody owns, a promise repeated without being done), so every
flag must cite at least two different meetings. That rule lives here, in code,
not only in the prompt.
"""
from typing import Literal

from pydantic import Field, model_validator

from standup_copilot.domain.entities.research import Finding, ResearchReport

FlagKind = Literal["slipped_date", "reversed_decision", "unowned_work", "repeat_promise"]

FLAG_LABELS: dict[str, str] = {
    "slipped_date": "Slipped date",
    "reversed_decision": "Reversed decision",
    "unowned_work": "Nobody owns it",
    "repeat_promise": "Repeat promise",
}
MAX_FLAGS = 5


class BriefFlag(Finding):
    kind: FlagKind = Field(description="which pattern this flag is")

    @model_validator(mode="after")
    def _across_meetings(self) -> "BriefFlag":
        meetings = {c.meeting_id for c in self.citations}
        if len(meetings) < 2:
            raise ValueError("a flag is a pattern across meetings: cite at least two "
                             "different meetings (e.g. the first and the latest mention)")
        return self


class StandupBrief(ResearchReport):
    answer: str = Field(min_length=1, description="1-2 sentence summary of the brief")
    findings: list[BriefFlag] = Field(
        default_factory=list, max_length=MAX_FLAGS,
        description="the flags, most important first")
