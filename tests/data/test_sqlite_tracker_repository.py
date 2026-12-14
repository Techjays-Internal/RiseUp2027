import pytest

from standup_copilot.data.repositories.sqlite_tracker_repository import (
    SqliteTrackerRepository,
)
from tests.contracts.tracker_repository_contract import (
    TrackerRepositoryContract,
    make_item,
)


class TestSqliteTrackerRepository(TrackerRepositoryContract):
    @pytest.fixture
    def repo(self, tmp_path):
        return SqliteTrackerRepository(tmp_path / "nested" / "tracker.db")

    def test_ids_increment_after_seed(self, repo):
        repo.seed([make_item(id=10)])
        assert repo.add(make_item()) == 11


def test_sqlite_persists_across_instances(tmp_path):
    path = tmp_path / "tracker.db"
    first = SqliteTrackerRepository(path)
    new_id = first.add(make_item(summary="durable"))
    second = SqliteTrackerRepository(path)
    assert second.get(new_id).summary == "durable"


def test_sqlite_memory_keeps_state_for_lifetime():
    repo = SqliteTrackerRepository(":memory:")
    new_id = repo.add(make_item())
    assert repo.get(new_id) is not None


def test_old_tracker_gains_closure_columns_and_credits_agent(tmp_path):
    import sqlite3
    from datetime import date
    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute("""CREATE TABLE items (id INTEGER PRIMARY KEY, type TEXT NOT NULL,
        summary TEXT NOT NULL, owner TEXT NOT NULL, due_date TEXT, state TEXT NOT NULL,
        first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, source_quote TEXT NOT NULL,
        meeting_date TEXT NOT NULL)""")
    conn.execute("INSERT INTO items VALUES (1,'action','a','Hari',NULL,'resolved',"
                 "'2026-11-30','2026-12-02','q','2026-12-02')")
    conn.execute("INSERT INTO items VALUES (2,'action','b','Hari',NULL,'open',"
                 "'2026-11-30','2026-11-30','q','2026-11-30')")
    conn.commit()
    conn.close()
    repo = SqliteTrackerRepository(db)
    done, still_open = repo.get(1), repo.get(2)
    assert (done.closed_on, done.closed_by, done.closed_quote) == (date(2026, 12, 2), "agent", "")
    assert still_open.closed_on is None and still_open.closed_by is None
    repo.close()
    again = SqliteTrackerRepository(db)  # reopening does not re-run the backfill
    assert again.get(1).closed_by == "agent"


def test_old_tracker_gets_the_proposal_columns(tmp_path):
    import sqlite3
    from standup_copilot.data.repositories.sqlite_tracker_repository import (
        SqliteTrackerRepository)
    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute("""CREATE TABLE items (id INTEGER PRIMARY KEY, type TEXT NOT NULL,
        summary TEXT NOT NULL, owner TEXT NOT NULL, due_date TEXT, state TEXT NOT NULL,
        first_seen TEXT NOT NULL, last_seen TEXT NOT NULL, source_quote TEXT NOT NULL,
        meeting_date TEXT NOT NULL, closed_on TEXT, closed_by TEXT,
        closed_quote TEXT NOT NULL DEFAULT '')""")
    conn.execute("INSERT INTO items VALUES (1,'action','x','Maya',NULL,'open','2026-12-01',"
                 "'2026-12-01','q','2026-12-01',NULL,NULL,'')")
    conn.commit()
    conn.close()
    repo = SqliteTrackerRepository(db)
    item = repo.get(1)
    assert (item.proposed_close, item.proposed_on, item.summary) == ("", None, "x")
    repo.close()
