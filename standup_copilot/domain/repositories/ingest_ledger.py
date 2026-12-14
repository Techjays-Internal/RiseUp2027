"""Ingest ledger abstraction: which source items were processed, failed or pending."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal


@dataclass(frozen=True)
class LedgerEntry:
    source_id: str
    meeting_slug: str
    meeting_date: date | None
    email_time: datetime | None
    status: Literal["done", "failed", "pending"]
    attempts: int
    detail: str
    doc_id: str = ""  # the notes Doc behind the email ("" when unknown)
    outage_retries: int = 0  # model-outage retries that did not count as attempts


class IngestLedger(ABC):
    @abstractmethod
    def get(self, source_id: str) -> LedgerEntry | None: ...

    @abstractmethod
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
        """Upsert an entry.

        * ``attempts`` increments only when ``count_attempt``; ``outage_retries``
          only when ``count_outage``.
        * An empty/None ``meeting_slug``, ``meeting_date``, ``email_time`` or
          ``doc_id`` never overwrites a stored non-empty value (an outage that
          knows nothing about the item must not wipe what an earlier run learned).
        """

    @abstractmethod
    def done_ids(self) -> set[str]: ...

    @abstractmethod
    def done_doc_ids(self) -> set[str]:
        """Non-empty ``doc_id`` values of ``done`` entries."""

    @abstractmethod
    def retry_candidates(self, max_attempts: int) -> list[LedgerEntry]:
        """Entries that are ``failed`` with attempts < max_attempts, or ``pending``."""

    @abstractmethod
    def capped_ids(self, max_attempts: int) -> set[str]:
        """Ids of ``failed`` entries with attempts >= max_attempts (given up on)."""

    @abstractmethod
    def reset_failed(self) -> int:
        """Reset attempts (and outage retries) of all failed entries; returns how many."""

    @abstractmethod
    def latest_done_date(self) -> date | None: ...

    @abstractmethod
    def forget_open_prefix(self, prefix: str) -> int:
        """Delete every ``pending``/``failed`` entry whose id starts with ``prefix``
        (literally); returns how many. ``done`` entries are kept.

        Used when an account is disconnected: its unfinished emails are forgotten, not
        marked done, so reconnecting the account (same key) finds them again."""

    @abstractmethod
    def prefix_bare_ids(self, prefix: str) -> int:
        """Rename every id without ``:`` to ``prefix + id``; returns how many."""

    @abstractmethod
    def has_prefix(self, prefix: str) -> bool:
        """Whether any entry's id starts with ``prefix``."""

    @abstractmethod
    def done_meetings(self) -> dict[tuple[str, date], set[str]]:
        """``(meeting_slug, meeting_date) -> source ids`` of ``done`` entries that
        have a non-empty slug and a date."""
