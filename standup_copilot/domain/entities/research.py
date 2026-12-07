"""The research agent's final answer: a report whose every finding is cited."""
from pydantic import BaseModel, Field, model_validator


class Citation(BaseModel):
    meeting_id: str = Field(min_length=1, description="e.g. acme-standup/2026-11-02")
    line: int = Field(ge=1, description="1-based line number from read_meeting/search_meetings")
    quote: str = Field(min_length=1, description="exact words copied from that line")


class Finding(BaseModel):
    claim: str = Field(min_length=1, description="one fact, in your own words")
    citations: list[Citation] = Field(min_length=1)


class ResearchReport(BaseModel):
    question: str = Field(min_length=1)
    answer: str = Field(min_length=1, description="direct answer, 1-4 sentences")
    findings: list[Finding] = Field(
        default_factory=list, description="evidence, oldest first")
    open_questions: list[str] = Field(
        default_factory=list, description="things the meetings leave unresolved")
    no_record: bool = Field(
        default=False, description="true when the meetings hold no answer")

    @model_validator(mode="after")
    def _evidence(self) -> "ResearchReport":
        if not self.no_record and not self.findings:
            raise ValueError("findings are required unless no_record is true")
        return self

    def cited_meetings(self) -> set[str]:
        return {c.meeting_id for f in self.findings for c in f.citations}
