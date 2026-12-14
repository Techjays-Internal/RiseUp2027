"""Shared contract: every FeedbackLog implementation must pass this (LSP)."""
from datetime import datetime

import pytest

from standup_copilot.domain.entities.feedback import FeedbackEvent
from standup_copilot.domain.repositories.feedback_log import FeedbackLog


def event(n, action="edit"):
    return FeedbackEvent(at=datetime(2026, 12, 10, 9, n), meeting="acme-standup", item_id=n,
                         action=action, item_type="action", summary=f"thing {n}",
                         changes={"owner": ["unknown", "Maya"]} if action == "edit" else {},
                         quote="it's done" if action != "edit" else "")


class FeedbackLogContract:
    @pytest.fixture
    def log(self) -> FeedbackLog:
        raise NotImplementedError

    def test_empty_at_first(self, log):
        assert log.events() == []

    def test_events_round_trip_in_order(self, log):
        events = [event(1), event(2, "accept_close"), event(3, "reject_close")]
        for e in events:
            log.record(e)
        assert log.events() == events
