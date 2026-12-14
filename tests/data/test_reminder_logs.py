import pytest

from standup_copilot.data.repositories.in_memory_reminder_log import InMemoryReminderLog
from standup_copilot.data.repositories.sqlite_reminder_log import SqliteReminderLog
from tests.contracts.reminder_log_contract import T1, ReminderLogContract


class TestInMemoryReminderLog(ReminderLogContract):
    @pytest.fixture
    def log(self):
        return InMemoryReminderLog()


class TestSqliteReminderLog(ReminderLogContract):
    @pytest.fixture
    def log(self, tmp_path):
        log = SqliteReminderLog(tmp_path / "sub" / "reminders.db")
        yield log
        log.close()


def test_sqlite_persists(tmp_path):
    SqliteReminderLog(tmp_path / "r.db").mark_sent("digest:2026-12-01", T1)
    again = SqliteReminderLog(tmp_path / "r.db")
    assert again.was_sent("digest:2026-12-01") and again.last_sent("digest") == T1
