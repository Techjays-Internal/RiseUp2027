"""Meeting transcript entities produced by a transcript source."""
import re
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


_DOC_ID_RE = re.compile(r"/document/(?:u/\d+/)?d/([A-Za-z0-9_-]+)")


def _to_utc(v: datetime) -> datetime:
    if v.tzinfo is None or v.utcoffset() is None:
        raise ValueError("email_time must be timezone-aware")
    return v.astimezone(timezone.utc)


class MeetingTranscript(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_id: str
    meeting_title: str
    meeting_date: date
    email_time: datetime
    transcript: str
    doc_url: str

    @field_validator("transcript")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("transcript must be non-empty")
        return v

    @property
    def doc_id(self) -> str:
        """The Google Doc id in ``doc_url`` ("" when the URL has none)."""
        m = _DOC_ID_RE.search(self.doc_url)
        return m.group(1) if m else ""

    @field_validator("email_time")
    @classmethod
    def _aware(cls, v: datetime) -> datetime:
        return _to_utc(v)


class FetchProblem(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_id: str
    meeting_title: str
    meeting_date: date | None
    email_time: datetime | None
    # "unavailable": a transient outage (offline, timeout, HTTP 429/5xx) hid the item
    kind: Literal["no_transcript", "no_access", "unparseable", "unavailable"]
    reason: str

    @field_validator("email_time")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        return None if v is None else _to_utc(v)


class FetchResult(BaseModel):
    transcripts: list[MeetingTranscript] = []
    problems: list[FetchProblem] = []
    filtered_ids: list[str] = []  # dropped by the source's title filter, never read
