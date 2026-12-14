import pytest

from standup_copilot.data.repositories.in_memory_feedback_log import InMemoryFeedbackLog
from standup_copilot.data.repositories.jsonl_feedback_log import JsonlFeedbackLog
from tests.contracts.feedback_log_contract import FeedbackLogContract, event


class TestInMemoryFeedbackLog(FeedbackLogContract):
    @pytest.fixture
    def log(self):
        return InMemoryFeedbackLog()


class TestJsonlFeedbackLog(FeedbackLogContract):
    @pytest.fixture
    def log(self, tmp_path):
        return JsonlFeedbackLog(tmp_path / "sub" / "feedback.jsonl")


def test_torn_line_is_skipped(tmp_path):
    path = tmp_path / "feedback.jsonl"
    log = JsonlFeedbackLog(path)
    log.record(event(1))
    with path.open("a") as f:
        f.write('{"at": "2026-12-10T09')
    assert [e.item_id for e in log.events()] == [1]
