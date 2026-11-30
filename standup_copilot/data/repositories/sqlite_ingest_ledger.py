"""SQLite-backed IngestLedger (stdlib sqlite3; dates ISO text, email_time ISO-8601 UTC)."""
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Literal

from standup_copilot.domain.repositories.ingest_ledger import IngestLedger, LedgerEntry

_SCHEMA = """
CREATE TABLE IF NOT EXISTS ingest (
    source_id TEXT PRIMARY KEY,
    meeting_slug TEXT NOT NULL,
    meeting_date TEXT,
    email_time TEXT,
    status TEXT NOT NULL CHECK (status IN ('done', 'failed', 'pending')),
    attempts INTEGER NOT NULL,
    detail TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    doc_id TEXT NOT NULL DEFAULT '',
    outage_retries INTEGER NOT NULL DEFAULT 0
)
"""
# Columns added after the first schema: (name, definition) for ALTER TABLE on old dbs.
_ADDED_COLUMNS = (
    ("doc_id", "TEXT NOT NULL DEFAULT ''"),
    ("outage_retries", "INTEGER NOT NULL DEFAULT 0"),
)
_UPSERT = """
INSERT INTO ingest (source_id, meeting_slug, meeting_date, email_time, status,
                    attempts, detail, updated_at, doc_id, outage_retries)
VALUES (:source_id, :meeting_slug, :meeting_date, :email_time, :status,
        :increment, :detail, :updated_at, :doc_id, :outage)
ON CONFLICT(source_id) DO UPDATE SET
    meeting_slug = CASE WHEN excluded.meeting_slug = '' THEN ingest.meeting_slug
                        ELSE excluded.meeting_slug END,
    meeting_date = COALESCE(excluded.meeting_date, ingest.meeting_date),
    email_time = COALESCE(excluded.email_time, ingest.email_time),
    doc_id = CASE WHEN excluded.doc_id = '' THEN ingest.doc_id ELSE excluded.doc_id END,
    status = excluded.status,
    attempts = ingest.attempts + :increment,
    outage_retries = ingest.outage_retries + :outage,
    detail = excluded.detail,
    updated_at = excluded.updated_at
"""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


def _row_to_entry(row: sqlite3.Row) -> LedgerEntry:
    return LedgerEntry(
        source_id=row["source_id"],
        meeting_slug=row["meeting_slug"],
        meeting_date=date.fromisoformat(row["meeting_date"]) if row["meeting_date"] else None,
        email_time=(datetime.fromisoformat(row["email_time"]).astimezone(timezone.utc)
                    if row["email_time"] else None),
        status=row["status"],
        attempts=row["attempts"],
        detail=row["detail"],
        doc_id=row["doc_id"],
        outage_retries=row["outage_retries"],
    )


class SqliteIngestLedger(IngestLedger):
    def __init__(
        self, path: str | Path, clock: Callable[[], datetime] = _utc_now
    ) -> None:
        target = str(path)
        if target != ":memory:":
            Path(target).parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock
        # The Streamlit UI calls in from worker threads; sqlite3 serialises access.
        self._conn = sqlite3.connect(target, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._conn:
            self._conn.execute(_SCHEMA)
            self._migrate()

    def _migrate(self) -> None:
        """Add columns a dev db created before they existed is missing."""
        have = {r["name"] for r in self._conn.execute("PRAGMA table_info(ingest)")}
        for name, definition in _ADDED_COLUMNS:
            if name not in have:
                self._conn.execute(f"ALTER TABLE ingest ADD COLUMN {name} {definition}")

    def get(self, source_id: str) -> LedgerEntry | None:
        row = self._conn.execute(
            "SELECT * FROM ingest WHERE source_id = ?", (source_id,)
        ).fetchone()
        return _row_to_entry(row) if row else None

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
        with self._conn:
            self._conn.execute(_UPSERT, {
                "source_id": source_id,
                "meeting_slug": meeting_slug,
                "meeting_date": meeting_date.isoformat() if meeting_date else None,
                "email_time": _utc_iso(email_time) if email_time else None,
                "status": status,
                "increment": 1 if count_attempt else 0,
                "outage": 1 if count_outage else 0,
                "doc_id": doc_id or "",
                "detail": detail,
                "updated_at": _utc_iso(self._clock()),
            })

    def done_ids(self) -> set[str]:
        rows = self._conn.execute("SELECT source_id FROM ingest WHERE status = 'done'")
        return {r["source_id"] for r in rows}

    def done_doc_ids(self) -> set[str]:
        rows = self._conn.execute(
            "SELECT DISTINCT doc_id FROM ingest WHERE status = 'done' AND doc_id != ''")
        return {r["doc_id"] for r in rows}

    def retry_candidates(self, max_attempts: int) -> list[LedgerEntry]:
        rows = self._conn.execute(
            "SELECT * FROM ingest WHERE status = 'pending' "
            "OR (status = 'failed' AND attempts < ?) ORDER BY source_id",
            (max_attempts,),
        )
        return [_row_to_entry(r) for r in rows]

    def capped_ids(self, max_attempts: int) -> set[str]:
        rows = self._conn.execute(
            "SELECT source_id FROM ingest WHERE status = 'failed' AND attempts >= ?",
            (max_attempts,),
        )
        return {r["source_id"] for r in rows}

    def reset_failed(self) -> int:
        with self._conn:
            cur = self._conn.execute(
                "UPDATE ingest SET attempts = 0, outage_retries = 0 WHERE status = 'failed'"
            )
        return cur.rowcount

    def latest_done_date(self) -> date | None:
        row = self._conn.execute(
            "SELECT MAX(meeting_date) AS d FROM ingest WHERE status = 'done'"
        ).fetchone()
        return date.fromisoformat(row["d"]) if row["d"] else None

    def close(self) -> None:
        self._conn.close()

    def settle_prefix(self, prefix: str, detail: str) -> int:
        with self._conn:
            cur = self._conn.execute(
                "UPDATE ingest SET status = 'done', detail = ?, updated_at = ?, "
                "doc_id = '', meeting_slug = '' "
                "WHERE status IN ('pending', 'failed') "
                "AND substr(source_id, 1, length(?)) = ?",
                (detail, _utc_iso(self._clock()), prefix, prefix),
            )
        return cur.rowcount

    def prefix_bare_ids(self, prefix: str) -> int:
        with self._conn:
            cur = self._conn.execute(
                "UPDATE ingest SET source_id = ? || source_id "
                "WHERE instr(source_id, ':') = 0",
                (prefix,),
            )
        return cur.rowcount

    def has_prefix(self, prefix: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM ingest WHERE substr(source_id, 1, length(?)) = ? LIMIT 1",
            (prefix, prefix),
        ).fetchone()
        return row is not None

    def done_meetings(self) -> dict[tuple[str, date], set[str]]:
        rows = self._conn.execute(
            "SELECT source_id, meeting_slug, meeting_date FROM ingest "
            "WHERE status = 'done' AND meeting_slug != '' AND meeting_date IS NOT NULL")
        grouped: dict[tuple[str, date], set[str]] = {}
        for r in rows:
            key = (r["meeting_slug"], date.fromisoformat(r["meeting_date"]))
            grouped.setdefault(key, set()).add(r["source_id"])
        return grouped
