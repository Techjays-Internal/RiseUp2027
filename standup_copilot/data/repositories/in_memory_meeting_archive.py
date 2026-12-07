"""In-memory meeting archive (tests and throwaway runs)."""
import re

from standup_copilot.domain.entities.meeting_record import (
    MeetingRecord,
    MeetingSummary,
    TranscriptLine,
    speaker_of,
    split_lines,
)
from standup_copilot.domain.repositories.meeting_archive import MeetingArchive

_WORD = re.compile(r"[A-Za-z0-9]+")


def _words(text: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(text)}


class InMemoryMeetingArchive(MeetingArchive):
    def __init__(self) -> None:
        self._records: dict[str, MeetingRecord] = {}

    def add(self, record: MeetingRecord) -> str:
        self._records[record.id] = record
        return record.id

    def _ordered(self) -> list[MeetingRecord]:
        return sorted(self._records.values(), key=lambda r: (r.meeting_date, r.id))

    def list_meetings(self, meeting_slug=None, since=None, until=None) -> list[MeetingSummary]:
        out = []
        for r in self._ordered():
            if meeting_slug and r.meeting_slug != meeting_slug:
                continue
            if since and r.meeting_date < since or until and r.meeting_date > until:
                continue
            lines = split_lines(r.transcript)
            speakers: list[str] = []
            for text in lines:
                who = speaker_of(text)
                if who and who not in speakers:
                    speakers.append(who)
            out.append(MeetingSummary(id=r.id, meeting_slug=r.meeting_slug,
                                      meeting_title=r.meeting_title, meeting_date=r.meeting_date,
                                      line_count=len(lines), speakers=speakers))
        return out

    def search(self, query: str, meeting_slug=None, limit: int = 20) -> list[TranscriptLine]:
        wanted = _words(query)
        if not wanted or limit < 1:
            return []
        scored = []
        for r in self._ordered():
            if meeting_slug and r.meeting_slug != meeting_slug:
                continue
            for i, text in enumerate(split_lines(r.transcript), start=1):
                score = len(wanted & _words(text))
                if score:
                    scored.append((-score, r.meeting_date, i, TranscriptLine(
                        meeting_id=r.id, meeting_date=r.meeting_date, line=i, text=text)))
        scored.sort(key=lambda t: t[:3])
        return [t[3] for t in scored[:limit]]

    def read(self, meeting_id: str, start: int = 1, end: int | None = None):
        r = self._records.get(meeting_id)
        if r is None:
            return None
        return [TranscriptLine(meeting_id=meeting_id, meeting_date=r.meeting_date,
                               line=i, text=text)
                for i, text in enumerate(split_lines(r.transcript), start=1)
                if i >= start and (end is None or i <= end)]
