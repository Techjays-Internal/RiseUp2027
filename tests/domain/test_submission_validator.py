from datetime import date

from standup_copilot.data.repositories.in_memory_tracker_repository import InMemoryTrackerRepository
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.usecases.submission_validator import SubmissionValidator

TRANSCRIPT = "Ana: I will fix login by Friday."


def _v():
    repo = InMemoryTrackerRepository()
    repo.seed([TrackerItem(id=1, type="action", summary="s", owner="Ana", due_date="unknown",
                           state="open", first_seen=date(2026, 1, 1), last_seen=date(2026, 1, 1),
                           source_quote="q", meeting_date=date(2026, 1, 1))])
    return SubmissionValidator(repo)


def _item(**kw):
    d = {"type": "action", "summary": "Fix login", "owner": "Ana",
         "source_quote": "I will fix login by Friday", "status": "new"}
    d.update(kw)
    return d


def test_validator_empty_items_ok():
    ex, errs = _v().validate({"meeting_date": "2026-01-01", "items": []}, TRANSCRIPT)
    assert ex is not None and errs == []


def test_validator_flags_ungrounded():
    ex, errs = _v().validate({"meeting_date": "2026-01-01",
                              "items": [_item(), _item(source_quote="invented")]}, TRANSCRIPT)
    assert ex is None
    assert errs == ["item 1: source_quote not found in transcript"]


def test_validator_flags_unknown_tracker_id():
    ex, errs = _v().validate({"meeting_date": "2026-01-01",
                              "items": [_item(status="update", tracker_id=99)]}, TRANSCRIPT)
    assert ex is None
    assert errs == ["item 0: tracker_id 99 does not exist"]


def test_validator_accepts_valid_tracker_id():
    ex, errs = _v().validate({"meeting_date": "2026-01-01",
                              "items": [_item(status="update", tracker_id=1)]}, TRANSCRIPT)
    assert errs == [] and ex is not None


def test_validator_reports_schema_errors_without_raising():
    for bad in ({}, {"meeting_date": "x", "items": "no"}, "str", None, [1]):
        ex, errs = _v().validate(bad, TRANSCRIPT)
        assert ex is None and errs


def test_validator_schema():
    assert "items" in _v().schema()["properties"]


def test_validator_guards_reader_exceptions():
    from standup_copilot.domain.repositories.tracker_repository import TrackerReader

    class Broken(TrackerReader):
        def get(self, id):
            raise RuntimeError("db down")

        def search(self, query, type=None, limit=10):
            return []

        def list_open(self, type=None):
            return []

        def all(self):
            return []

    ex, errs = SubmissionValidator(Broken()).validate(
        {"meeting_date": "2026-01-01", "items": [_item(status="update", tracker_id=7)]}, TRANSCRIPT)
    assert ex is None
    assert errs == ["item 0: tracker_id 7 could not be checked: db down"]


def test_validator_rejects_duplicate_tracker_id():
    ex, errs = _v().validate({"meeting_date": "2026-01-01", "items": [
        _item(status="update", tracker_id=1),
        _item(),
        _item(status="resolved", tracker_id=1),
    ]}, TRANSCRIPT)
    assert ex is None
    assert errs == ["item 2: tracker_id 1 used more than once"]
