"""Decorates a transcript run so every processed transcript is also archived for
research. Archiving is best effort: a failure is logged and never blocks
extraction."""
import logging
from typing import Protocol

from standup_copilot.domain.entities.meeting_record import MeetingRecord
from standup_copilot.domain.repositories.agent_engine import AgentRequest
from standup_copilot.domain.repositories.meeting_archive import MeetingArchiveWriter

_log = logging.getLogger(__name__)


class _Run(Protocol):
    def execute(self, request: AgentRequest): ...


class ArchivingRun:
    def __init__(self, inner: _Run, writer: MeetingArchiveWriter,
                 meeting_slug: str, meeting_title: str | None = None) -> None:
        self._inner = inner
        self._writer = writer
        self._slug = meeting_slug
        self._title = meeting_title or meeting_slug

    def execute(self, request: AgentRequest):
        try:
            self._writer.add(MeetingRecord(
                meeting_slug=self._slug, meeting_title=self._title,
                meeting_date=request.meeting_date, transcript=request.transcript))
        except Exception:  # noqa: BLE001 -- research archive must never block ingest
            _log.exception("could not archive %s %s", self._slug, request.meeting_date)
        return self._inner.execute(request)
