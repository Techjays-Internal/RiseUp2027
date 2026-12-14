"""Backfills the research archive from meetings the ingest already processed.

Reads each processed meeting's notes Doc again (read-only) and archives its
transcript. Extraction is not re-run and trackers are untouched. Meetings
already in the archive are skipped, so the backfill can be re-run safely.
"""
from collections.abc import Callable
from dataclasses import dataclass, field

from standup_copilot.domain.entities.meeting_record import MeetingRecord, meeting_id
from standup_copilot.domain.repositories.ingest_ledger import IngestLedger
from standup_copilot.domain.repositories.meeting_archive import MeetingArchive
from standup_copilot.domain.rules.accounts import split_source_id

# (account key, doc id) -> transcript text, or None when the Doc has no transcript.
ReadTranscript = Callable[[str, str], str | None]


@dataclass
class BackfillReport:
    archived: list[str] = field(default_factory=list)
    already: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


class BackfillArchive:
    def __init__(self, ledger: IngestLedger, archive: MeetingArchive,
                 read_transcript: ReadTranscript) -> None:
        self._ledger = ledger
        self._archive = archive
        self._read = read_transcript

    def execute(self) -> BackfillReport:
        report = BackfillReport()
        existing = {m.id for m in self._archive.list_meetings()}
        meetings = self._ledger.done_meetings()
        for (slug, day), source_ids in sorted(meetings.items(), key=lambda kv: (kv[0][1], kv[0][0])):
            mid = meeting_id(slug, day)
            if mid in existing:
                report.already.append(mid)
                continue
            candidates = [e for e in (self._ledger.get(s) for s in sorted(source_ids))
                          if e is not None and e.doc_id]
            if not candidates:
                report.problems.append(f"{mid}: no notes Doc recorded")
                continue
            text, errors = None, []
            for entry in candidates:  # any account's copy of the Doc will do
                key, _ = split_source_id(entry.source_id)
                try:
                    text = self._read(key, entry.doc_id)
                except Exception as e:  # noqa: BLE001 -- report per meeting, keep going
                    errors.append(f"{type(e).__name__}: {e}")
                    continue
                if text and text.strip():
                    break
            if not text or not text.strip():
                report.problems.append(f"{mid}: " + ("; ".join(errors) or "Doc has no transcript"))
                continue
            try:
                self._archive.add(MeetingRecord(meeting_slug=slug, meeting_title=slug,
                                                meeting_date=day, transcript=text))
            except Exception as e:  # noqa: BLE001
                report.problems.append(f"{mid}: could not archive: {e}")
                continue
            existing.add(mid)
            report.archived.append(mid)
        return report
