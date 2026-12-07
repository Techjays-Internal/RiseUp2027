from datetime import date

import pytest

from standup_copilot.data.repositories.in_memory_tracker_repository import (
    InMemoryTrackerRepository)
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.usecases.edit_item import EditItem

D = date(2026, 12, 1)
TODAY = date(2026, 12, 3)


def _repo(**kw):
    repo = InMemoryTrackerRepository()
    data = dict(type="action", summary="Ship", owner="Hari", due_date="2026-12-04",
                state="open", first_seen=D, last_seen=D, source_quote="q", meeting_date=D)
    data.update(kw)
    item_id = repo.add(TrackerItem(**data))
    return repo, EditItem(repo, repo, today=lambda: TODAY), item_id


def test_add_and_remove_owners():
    repo, edit, i = _repo(owner="Hari, Sam")
    assert edit.execute(i, ["Sam", "Leo", " leo ", ""], date(2026, 12, 4), "open")
    assert repo.get(i).owner == "Sam, Leo"


def test_no_owners_becomes_unknown():
    repo, edit, i = _repo()
    edit.execute(i, [], date(2026, 12, 4), "open")
    assert repo.get(i).owner == "unknown"


def test_due_date_set_and_cleared():
    repo, edit, i = _repo()
    edit.execute(i, ["Hari"], date(2026, 12, 9), "open")
    assert repo.get(i).due_date == "2026-12-09"
    edit.execute(i, ["Hari"], None, "open")
    assert repo.get(i).due_date is None


def test_unknown_due_date_left_blank_is_unchanged():
    repo, edit, i = _repo(due_date="unknown")
    assert not edit.execute(i, ["Hari"], None, "open")
    assert repo.get(i).due_date == "unknown"


@pytest.mark.parametrize("state", ["resolved", "ignored", "open"])
def test_state(state):
    repo, edit, i = _repo()
    edit.execute(i, ["Hari"], date(2026, 12, 4), state)
    assert repo.get(i).state == state


def test_unchanged_returns_false_and_keeps_other_fields():
    repo, edit, i = _repo()
    assert not edit.execute(i, ["Hari"], date(2026, 12, 4), "open")
    edit.execute(i, ["Hari"], date(2026, 12, 4), "resolved")
    got = repo.get(i)
    assert (got.summary, got.last_seen, got.source_quote) == ("Ship", D, "q")


def test_errors():
    repo, edit, i = _repo()
    with pytest.raises(KeyError):
        edit.execute(999, [], None, "open")
    with pytest.raises(ValueError):
        edit.execute(i, [], None, "closed")  # type: ignore[arg-type]


@pytest.mark.parametrize("state", ["resolved", "ignored"])
def test_closing_by_hand_is_recorded_as_yours_today(state):
    repo, edit, i = _repo()
    edit.execute(i, ["Hari"], date(2026, 12, 4), state)
    got = repo.get(i)
    assert (got.closed_on, got.closed_by, got.closed_quote) == (TODAY, "you", "")


def test_reopening_clears_the_closure():
    repo, edit, i = _repo(state="resolved", closed_on=D, closed_by="agent", closed_quote="done")
    edit.execute(i, ["Hari"], date(2026, 12, 4), "open")
    got = repo.get(i)
    assert (got.state, got.closed_on, got.closed_by, got.closed_quote) == ("open", None, None, "")


def test_editing_owner_keeps_the_agents_closure():
    repo, edit, i = _repo(state="resolved", closed_on=D, closed_by="agent", closed_quote="done")
    edit.execute(i, ["Hari", "Sam"], date(2026, 12, 4), "resolved")
    got = repo.get(i)
    assert (got.closed_on, got.closed_by, got.closed_quote) == (D, "agent", "done")
