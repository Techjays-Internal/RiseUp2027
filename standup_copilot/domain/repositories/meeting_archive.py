"""Meeting archive abstraction: stores transcripts, answers search and reads."""
from abc import ABC, abstractmethod
from datetime import date

from standup_copilot.domain.entities.meeting_record import (
    MeetingRecord,
    MeetingSummary,
    TranscriptLine,
)


class MeetingArchiveReader(ABC):
    @abstractmethod
    def list_meetings(
        self, meeting_slug: str | None = None,
        since: date | None = None, until: date | None = None,
    ) -> list[MeetingSummary]:
        """Meetings oldest first, optionally filtered by slug and inclusive date range."""

    @abstractmethod
    def search(
        self, query: str, meeting_slug: str | None = None, limit: int = 20,
    ) -> list[TranscriptLine]:
        """Lines matching any of the query's words (case-insensitive), best matches
        first, at most ``limit``. An empty or punctuation-only query returns []."""

    @abstractmethod
    def read(
        self, meeting_id: str, start: int = 1, end: int | None = None,
    ) -> list[TranscriptLine] | None:
        """Lines ``start..end`` (1-based, inclusive) of a meeting; ``None`` when the
        meeting is unknown."""


class MeetingArchiveWriter(ABC):
    @abstractmethod
    def add(self, record: MeetingRecord) -> str:
        """Store (or replace) a meeting and return its id."""


class MeetingArchive(MeetingArchiveReader, MeetingArchiveWriter, ABC):
    pass
