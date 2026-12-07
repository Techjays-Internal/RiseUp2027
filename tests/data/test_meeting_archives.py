import pytest

from standup_copilot.data.repositories.in_memory_meeting_archive import InMemoryMeetingArchive
from standup_copilot.data.repositories.sqlite_meeting_archive import (
    SqliteMeetingArchive,
    fts_query,
)
from tests.contracts.meeting_archive_contract import MeetingArchiveContract, T1, record


class TestInMemoryMeetingArchive(MeetingArchiveContract):
    @pytest.fixture
    def archive(self):
        return InMemoryMeetingArchive()


class TestSqliteMeetingArchive(MeetingArchiveContract):
    @pytest.fixture
    def archive(self, tmp_path):
        a = SqliteMeetingArchive(tmp_path / "sub" / "archive.db")
        yield a
        a.close()


def test_sqlite_archive_persists(tmp_path):
    path = tmp_path / "archive.db"
    a = SqliteMeetingArchive(path)
    a.add(record(2, T1))
    a.close()
    b = SqliteMeetingArchive(path)
    assert [m.id for m in b.list_meetings()] == ["acme-standup/2026-11-02"]
    assert b.search("sandbox")
    b.close()


def test_sqlite_search_stems_words(tmp_path):
    a = SqliteMeetingArchive(tmp_path / "a.db")
    a.add(record(2, "Priya: The launch slipped again."))
    assert a.search("slipping launches")
    a.close()


def test_fts_query_quotes_words():
    assert fts_query('stripe AND (keys"') == '"stripe" OR "AND" OR "keys"'
    assert fts_query("  -- ") == ""
