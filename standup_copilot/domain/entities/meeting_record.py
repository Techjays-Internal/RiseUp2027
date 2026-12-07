"""Archived meetings: the transcript corpus the research agent reads."""
from datetime import date

from pydantic import BaseModel, ConfigDict, field_validator


def meeting_id(meeting_slug: str, meeting_date: date) -> str:
    """Stable id of one meeting occurrence, e.g. ``acme-standup/2026-11-02``."""
    return f"{meeting_slug}/{meeting_date.isoformat()}"


class MeetingRecord(BaseModel):
    """One meeting's transcript as stored in the archive."""
    model_config = ConfigDict(frozen=True)

    meeting_slug: str
    meeting_title: str
    meeting_date: date
    transcript: str

    @field_validator("transcript")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("transcript must be non-empty")
        return v

    @property
    def id(self) -> str:
        return meeting_id(self.meeting_slug, self.meeting_date)


class MeetingSummary(BaseModel):
    """Metadata of an archived meeting (no transcript text)."""
    model_config = ConfigDict(frozen=True)

    id: str
    meeting_slug: str
    meeting_title: str
    meeting_date: date
    line_count: int
    speakers: list[str]


class TranscriptLine(BaseModel):
    """One non-empty line of an archived transcript; ``line`` is 1-based."""
    model_config = ConfigDict(frozen=True)

    meeting_id: str
    meeting_date: date
    line: int
    text: str


def split_lines(transcript: str) -> list[str]:
    """Non-empty, stripped transcript lines in order. The 1-based position in this
    list is the line number citations refer to."""
    return [ln.strip() for ln in transcript.splitlines() if ln.strip()]


def speaker_of(text: str) -> str | None:
    """``"Maya: Morning"`` -> ``"Maya"``; ``None`` when the line has no speaker tag."""
    head, sep, _ = text.partition(":")
    head = head.strip()
    if not sep or not head or len(head) > 40 or len(head.split()) > 4:
        return None
    return head
