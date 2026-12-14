"""Shared contract: every ReminderLog implementation must pass this (LSP)."""
from datetime import UTC, datetime

import pytest

from standup_copilot.domain.repositories.reminder_log import ReminderLog

T1 = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
T2 = datetime(2026, 12, 2, 9, 30, tzinfo=UTC)


class ReminderLogContract:
    @pytest.fixture
    def log(self) -> ReminderLog:
        raise NotImplementedError

    def test_unsent(self, log):
        assert not log.was_sent("digest:2026-12-01") and log.last_sent("digest") is None

    def test_mark_then_sent(self, log):
        log.mark_sent("digest:2026-12-01", T1)
        assert log.was_sent("digest:2026-12-01") and not log.was_sent("digest:2026-12-02")

    def test_mark_again_keeps_first_time(self, log):
        log.mark_sent("digest:2026-12-01", T1)
        log.mark_sent("digest:2026-12-01", T2)
        assert log.last_sent("digest") == T1

    def test_last_sent_by_kind(self, log):
        log.mark_sent("digest:2026-12-01", T1)
        log.mark_sent("digest:2026-12-02", T2)
        log.mark_sent("brief:x:1", T2)
        assert log.last_sent("digest") == T2
        assert log.last_sent("brief") == T2
        assert log.last_sent("dig") is None  # whole kind, not a prefix of it
