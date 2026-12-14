import sqlite3
import threading
from datetime import datetime, timezone

import pytest

from standup_copilot.data.repositories.sqlite_ingest_ledger import SqliteIngestLedger
from tests.contracts.ingest_ledger_contract import IngestLedgerContract, rec


class TestSqliteIngestLedger(IngestLedgerContract):
    @pytest.fixture
    def ledger(self, tmp_path):
        return SqliteIngestLedger(tmp_path / "nested" / "ingest.db")


def test_sqlite_ledger_persists_across_instances(tmp_path):
    path = tmp_path / "ingest.db"
    rec(SqliteIngestLedger(path), "m1", status="done")
    assert SqliteIngestLedger(path).done_ids() == {"m1"}


def test_sqlite_ledger_memory_keeps_state_for_lifetime():
    ledger = SqliteIngestLedger(":memory:")
    rec(ledger, "m1", status="failed")
    assert ledger.get("m1").attempts == 1


def test_sqlite_ledger_updated_at_uses_injected_clock(tmp_path):
    path = tmp_path / "ingest.db"
    fixed = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)
    ledger = SqliteIngestLedger(path, clock=lambda: fixed)
    rec(ledger, "m1", status="done")
    ledger.close()
    with sqlite3.connect(path) as conn:
        (updated_at,) = conn.execute(
            "SELECT updated_at FROM ingest WHERE source_id = 'm1'").fetchone()
    assert updated_at == fixed.isoformat()


def test_sqlite_ledger_rejects_unknown_status():
    ledger = SqliteIngestLedger(":memory:")
    with pytest.raises(sqlite3.IntegrityError):
        rec(ledger, "m1", status="bogus")


def test_sqlite_ledger_usable_from_another_thread(tmp_path):
    ledger = SqliteIngestLedger(tmp_path / "ingest.db")
    errors = []

    def work():
        try:
            rec(ledger, "m1", status="done")
        except Exception as e:  # pragma: no cover - surfaced via assert below
            errors.append(e)

    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    assert errors == []
    assert ledger.done_ids() == {"m1"}


def test_sqlite_ledger_close():
    ledger = SqliteIngestLedger(":memory:")
    ledger.close()
    with pytest.raises(sqlite3.ProgrammingError):
        ledger.done_ids()


def test_sqlite_ledger_migrates_old_schema(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE ingest (source_id TEXT PRIMARY KEY, meeting_slug TEXT NOT NULL, "
            "meeting_date TEXT, email_time TEXT, status TEXT NOT NULL CHECK (status IN "
            "('done', 'failed', 'pending')), attempts INTEGER NOT NULL, "
            "detail TEXT NOT NULL, updated_at TEXT NOT NULL)")
        conn.execute("INSERT INTO ingest VALUES ('m1', 's', '2026-01-05', NULL, 'failed', 1, "
                      "'x', '2026-01-05T00:00:00+00:00')")
    ledger = SqliteIngestLedger(path)
    got = ledger.get("m1")
    assert (got.doc_id, got.outage_retries, got.attempts) == ("", 0, 1)
    ledger.record("m1", "s", None, None, "done", "", True, doc_id="D", count_outage=False)
    assert ledger.done_doc_ids() == {"D"}
    SqliteIngestLedger(path)  # re-opening a migrated db is a no-op
