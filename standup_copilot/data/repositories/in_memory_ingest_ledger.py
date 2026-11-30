"""Dict-backed IngestLedger (entries are frozen, so returning them is safe)."""
from dataclasses import replace
from datetime import date, datetime, timezone
from typing import Literal

from standup_copilot.domain.repositories.ingest_ledger import IngestLedger, LedgerEntry


class InMemoryIngestLedger(IngestLedger):
    def __init__(self) -> None:
        self._entries: dict[str, LedgerEntry] = {}

    def get(self, source_id: str) -> LedgerEntry | None:
        return self._entries.get(source_id)

    def record(
        self,
        source_id: str,
        meeting_slug: str,
        meeting_date: date | None,
        email_time: datetime | None,
        status: Literal["done", "failed", "pending"],
        detail: str,
        count_attempt: bool,
        *,
        doc_id: str = "",
        count_outage: bool = False,
    ) -> None:
        previous = self._entries.get(source_id)
        attempts = (previous.attempts if previous else 0) + (1 if count_attempt else 0)
        outages = (previous.outage_retries if previous else 0) + (1 if count_outage else 0)
        if previous is not None:  # never blank a stored value with an empty one
            meeting_slug = meeting_slug or previous.meeting_slug
            meeting_date = meeting_date or previous.meeting_date
            email_time = email_time or previous.email_time
            doc_id = doc_id or previous.doc_id
        self._entries[source_id] = LedgerEntry(
            source_id=source_id,
            meeting_slug=meeting_slug,
            meeting_date=meeting_date,
            email_time=email_time.astimezone(timezone.utc) if email_time else None,
            status=status,
            attempts=attempts,
            detail=detail,
            doc_id=doc_id,
            outage_retries=outages,
        )

    def done_ids(self) -> set[str]:
        return {sid for sid, e in self._entries.items() if e.status == "done"}

    def done_doc_ids(self) -> set[str]:
        return {e.doc_id for e in self._entries.values() if e.status == "done" and e.doc_id}

    def retry_candidates(self, max_attempts: int) -> list[LedgerEntry]:
        return [
            self._entries[sid] for sid in sorted(self._entries)
            if self._entries[sid].status == "pending"
            or (self._entries[sid].status == "failed"
                and self._entries[sid].attempts < max_attempts)
        ]

    def capped_ids(self, max_attempts: int) -> set[str]:
        return {sid for sid, e in self._entries.items()
                if e.status == "failed" and e.attempts >= max_attempts}

    def reset_failed(self) -> int:
        failed = [sid for sid, e in self._entries.items() if e.status == "failed"]
        for sid in failed:
            self._entries[sid] = replace(self._entries[sid], attempts=0,
                                         outage_retries=0)
        return len(failed)

    def latest_done_date(self) -> date | None:
        dates = [e.meeting_date for e in self._entries.values()
                 if e.status == "done" and e.meeting_date is not None]
        return max(dates, default=None)

    def settle_prefix(self, prefix: str, detail: str) -> int:
        open_ids = [sid for sid, e in self._entries.items()
                    if sid.startswith(prefix) and e.status in ("pending", "failed")]
        for sid in open_ids:
            self._entries[sid] = replace(self._entries[sid], status="done", detail=detail,
                                         doc_id="", meeting_slug="")
        return len(open_ids)

    def prefix_bare_ids(self, prefix: str) -> int:
        bare = [sid for sid in self._entries if ":" not in sid]
        for sid in bare:
            entry = self._entries.pop(sid)
            self._entries[prefix + sid] = replace(entry, source_id=prefix + sid)
        return len(bare)

    def has_prefix(self, prefix: str) -> bool:
        return any(sid.startswith(prefix) for sid in self._entries)

    def done_meetings(self) -> dict[tuple[str, date], set[str]]:
        grouped: dict[tuple[str, date], set[str]] = {}
        for sid, e in self._entries.items():
            if e.status == "done" and e.meeting_slug and e.meeting_date is not None:
                grouped.setdefault((e.meeting_slug, e.meeting_date), set()).add(sid)
        return grouped
