from datetime import date

from standup_copilot.domain.entities.extraction import ExtractedItem
from standup_copilot.domain.rules.reconcile import (
    mark_resolved,
    merge_update,
    new_tracker_item,
)

D1 = date(2026, 12, 1)
D2 = date(2026, 12, 3)


def _existing():
    item = ExtractedItem(
        type="action", summary="Ship API", owner="Dana",
        due_date="2026-12-04", source_quote="q",
    )
    return new_tracker_item(item, D1)


def _update(**kw):
    base = dict(
        type="action", summary="Ship API v2", source_quote="q2",
        status="update", tracker_id=1,
    )
    base.update(kw)
    return ExtractedItem(**base)


def test_new_tracker_item_defaults():
    t = _existing()
    assert (t.id, t.state, t.first_seen, t.last_seen) == (None, "open", D1, D1)
    assert t.meeting_date == D1


def test_merge_keeps_known_owner_when_incoming_unknown():
    merged = merge_update(_existing(), _update(owner="unknown"), D2)
    assert merged.owner == "Dana"
    assert merged.due_date == "2026-12-04"
    assert merged.summary == "Ship API v2"


def test_merge_overwrites_with_known_values():
    merged = merge_update(_existing(), _update(owner="Sam", due_date="2026-12-09"), D2)
    assert (merged.owner, merged.due_date) == ("Sam", "2026-12-09")


def test_merge_updates_last_seen_not_first_seen():
    merged = merge_update(_existing(), _update(), D2)
    assert merged.first_seen == D1
    assert merged.last_seen == D2
    assert merged.meeting_date == D2


def test_mark_resolved_sets_state():
    r = mark_resolved(_existing(), D2, "API is shipped")
    assert r.state == "resolved"
    assert r.last_seen == D2
    assert (r.closed_on, r.closed_by, r.closed_quote) == (D2, "agent", "API is shipped")


def test_rules_do_not_mutate_input():
    e = _existing()
    snapshot = e.model_copy(deep=True)
    inc = _update()
    inc_snapshot = inc.model_copy(deep=True)
    merge_update(e, inc, D2)
    mark_resolved(e, D2)
    assert e == snapshot
    assert inc == inc_snapshot


def test_merge_keeps_an_ignored_item_ignored():
    ignored = _existing().model_copy(update={"state": "ignored"})
    assert merge_update(ignored, _update(), D2).state == "ignored"
