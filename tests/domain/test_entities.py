from datetime import date

import pytest
from pydantic import ValidationError

from standup_copilot.domain.entities.extraction import Extraction, ExtractedItem


def _item(**kw):
    base = dict(type="action", summary="Ship API", source_quote="ship the API")
    base.update(kw)
    return ExtractedItem(**base)


def test_action_due_date_iso_or_unknown():
    assert _item(due_date="2026-12-04").due_date == "2026-12-04"
    assert _item(due_date="unknown").due_date == "unknown"
    assert _item(due_date=None).due_date == "unknown"
    assert _item().due_date == "unknown"
    with pytest.raises(ValidationError):
        _item(due_date="next Friday")


def test_non_action_due_date_must_be_none():
    assert _item(type="blocker").due_date is None
    with pytest.raises(ValidationError):
        _item(type="risk", due_date="2026-12-04")


def test_update_requires_tracker_id():
    with pytest.raises(ValidationError):
        _item(status="update")
    with pytest.raises(ValidationError):
        _item(status="resolved")
    assert _item(status="update", tracker_id=3).tracker_id == 3


def test_new_forbids_tracker_id():
    with pytest.raises(ValidationError):
        _item(status="new", tracker_id=3)


def test_empty_items_is_valid():
    assert Extraction(meeting_date=date(2026, 12, 1), items=[]).items == []


def test_empty_summary_and_quote_rejected():
    with pytest.raises(ValidationError):
        _item(summary="")
    with pytest.raises(ValidationError):
        _item(source_quote="")
