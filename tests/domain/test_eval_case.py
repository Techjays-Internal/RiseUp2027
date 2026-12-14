import pytest
from pydantic import ValidationError

from standup_copilot.domain.entities.eval_case import EvalCase, ExpectedItem


def test_eval_case_requires_tracker_id_for_update_only_status():
    with pytest.raises(ValidationError):
        ExpectedItem(type="blocker", status="resolved")
    with pytest.raises(ValidationError):
        ExpectedItem(type="blocker", status=["update", "resolved"])
    ExpectedItem(type="blocker", status=["new", "update"])
    ExpectedItem(type="blocker", status="resolved", tracker_id=1)


def test_eval_case_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        EvalCase(id="x", meeting_date="2026-12-01", items=[], transcript="t", itmes=[])
    with pytest.raises(ValidationError):
        ExpectedItem(type="action", ownr="Leo")


def test_eval_case_accepts_plan_schema_example():
    case = EvalCase.model_validate({
        "id": "c04", "meeting_date": "2026-12-01", "category": "tracker-reconciliation", "tags": ["seeded"],
        "items": [{"type": "blocker", "owner": "Omar", "due_date": None,
                   "status": "resolved", "tracker_id": 1, "summary_keywords": ["migration"]}],
        "optional_items": [{"type": "action", "owner": "Leo", "status": "resolved",
                            "tracker_id": 2, "summary_keywords": ["time zone"]}],
        "max_extra_items": 1,
        "tracker_after": {"open_ids": [3, 4, 5], "resolved_ids": [1], "row_count": 5},
        "transcript": "hi",
    })
    assert case.items[0].due_date is None
    assert case.optional_items[0].due_date == "any"


def test_any_sentinel_rejected_inside_due_date_list():
    with pytest.raises(ValidationError, match="only valid on its own"):
        ExpectedItem(type="action", due_date=["any", "2026-12-04"])
    ExpectedItem(type="action", due_date="any")


@pytest.mark.parametrize("field", ["type", "owner", "due_date", "status"])
def test_empty_lists_rejected(field):
    kwargs = {"type": "action", "tracker_id": 1, field: []}
    with pytest.raises(ValidationError):
        ExpectedItem(**kwargs)
