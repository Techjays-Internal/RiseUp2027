from datetime import date

import pytest

from standup_copilot.data.repositories.sqlite_tracker_repository import SqliteTrackerRepository
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.presentation import di

D = date(2026, 12, 1)


def _seed(db):
    repo = SqliteTrackerRepository(db)
    i = repo.add(TrackerItem(type="action", summary="Ship", owner="Hari", due_date=None,
                             state="open", first_seen=D, last_seen=D, source_quote="q",
                             meeting_date=D))
    repo.close()
    return i


def test_edit_item_writes_the_meeting_tracker(tmp_path):
    i = _seed(tmp_path / "team-standup.db")
    assert di.edit_item("team-standup", i, ["Hari", "Sam"], date(2026, 12, 9), "ignored",
                        meetings_dir=tmp_path)
    got = SqliteTrackerRepository(tmp_path / "team-standup.db").get(i)
    assert (got.owner, got.due_date, got.state) == ("Hari, Sam", "2026-12-09", "ignored")


@pytest.mark.parametrize("slug", ["../x", "Bad Name", "missing-meeting"])
def test_edit_item_rejects_bad_or_missing_meeting(tmp_path, slug):
    with pytest.raises(ValueError):
        di.edit_item(slug, 1, [], None, "open", meetings_dir=tmp_path)
    assert not (tmp_path / "missing-meeting.db").exists()
