"""Shared contract: every TrackerRepository implementation must pass this (LSP)."""
from datetime import date

import pytest

from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.tracker_repository import TrackerRepository


def make_item(id=None, type="action", summary="Ship the thing", owner="Priya",
              state="open") -> TrackerItem:
    return TrackerItem(
        id=id, type=type, summary=summary, owner=owner, state=state,
        first_seen=date(2026, 12, 1), last_seen=date(2026, 12, 1),
        source_quote="quote", meeting_date=date(2026, 12, 1),
    )


class TrackerRepositoryContract:
    """Not collected directly; subclasses provide the ``repo`` fixture."""

    @pytest.fixture
    def repo(self) -> TrackerRepository:
        raise NotImplementedError("subclasses must provide a repo fixture")

    def test_add_then_get(self, repo):
        new_id = repo.add(make_item())
        got = repo.get(new_id)
        assert got is not None and got.id == new_id
        assert got.summary == "Ship the thing"
        assert repo.get(new_id + 999) is None

    def test_search_owner_case_insensitive(self, repo):
        repo.add(make_item(owner="Priya"))
        repo.add(make_item(owner="Sam", summary="Other"))
        results = repo.search("pRiYa")
        assert [r.owner for r in results] == ["Priya"]

    def test_list_open_excludes_resolved(self, repo):
        repo.add(make_item(summary="open one"))
        repo.add(make_item(summary="done one", state="resolved"))
        assert [i.summary for i in repo.list_open()] == ["open one"]

    def test_closure_round_trips(self, repo):
        item_id = repo.add(make_item())
        closed = repo.get(item_id).model_copy(update={
            "state": "resolved", "closed_on": date(2026, 12, 3), "closed_by": "agent",
            "closed_quote": "it's shipped"})
        repo.save(closed)
        got = repo.get(item_id)
        assert (got.closed_on, got.closed_by, got.closed_quote) == (
            date(2026, 12, 3), "agent", "it's shipped")
        assert repo.get(repo.add(make_item(summary="b"))).closed_on is None

    def test_close_proposal_round_trips_and_stays_open(self, repo):
        item_id = repo.add(make_item())
        repo.save(repo.get(item_id).model_copy(update={
            "proposed_close": "that's merged", "proposed_on": date(2026, 12, 4)}))
        got = repo.get(item_id)
        assert (got.proposed_close, got.proposed_on, got.awaiting_ok) == (
            "that's merged", date(2026, 12, 4), True)
        assert [i.id for i in repo.list_open()] == [item_id]
        fresh = repo.get(repo.add(make_item(summary="b")))
        assert (fresh.proposed_close, fresh.proposed_on) == ("", None)

    def test_list_open_excludes_ignored(self, repo):
        repo.add(make_item(summary="open one"))
        repo.add(make_item(summary="noise", state="ignored"))
        assert [i.summary for i in repo.list_open()] == ["open one"]

    def test_save_unknown_id_raises_keyerror(self, repo):
        with pytest.raises(KeyError):
            repo.save(make_item(id=12345))

    def test_seed_preserves_ids(self, repo):
        repo.seed([make_item(id=7), make_item(id=42, summary="b")])
        assert repo.get(7) is not None
        assert repo.get(42).summary == "b"

    def test_search_respects_limit(self, repo):
        for n in range(5):
            repo.add(make_item(summary=f"deploy step {n}"))
        assert len(repo.search("deploy", limit=3)) == 3

    def test_seed_idless_item_raises_and_is_atomic(self, repo):
        with pytest.raises(ValueError):
            repo.seed([make_item(id=5), make_item(id=None, summary="no id")])
        assert repo.all() == []

    def test_add_with_existing_id_raises(self, repo):
        repo.add(make_item(id=3, summary="first"))
        with pytest.raises(ValueError):
            repo.add(make_item(id=3, summary="dupe"))
        assert repo.get(3).summary == "first"

    def test_save_updates_existing_item(self, repo):
        new_id = repo.add(make_item())
        updated = repo.get(new_id).model_copy(
            update={"state": "resolved", "summary": "Changed", "due_date": "2026-12-05"}
        )
        repo.save(updated)
        got = repo.get(new_id)
        assert (got.state, got.summary, got.due_date) == ("resolved", "Changed", "2026-12-05")

    def test_search_honours_type_filter(self, repo):
        repo.add(make_item(type="action", summary="deploy a"))
        repo.add(make_item(type="blocker", summary="deploy b"))
        assert [i.type for i in repo.search("deploy", type="blocker")] == ["blocker"]

    def test_list_open_honours_type_filter(self, repo):
        repo.add(make_item(type="action", summary="a"))
        repo.add(make_item(type="blocker", summary="b"))
        assert [i.summary for i in repo.list_open(type="blocker")] == ["b"]

    def test_search_matches_summary(self, repo):
        repo.add(make_item(summary="Migrate Database", owner="Sam"))
        assert [i.summary for i in repo.search("database")] == ["Migrate Database"]

    def test_all_returns_every_item(self, repo):
        repo.add(make_item(summary="a"))
        repo.add(make_item(summary="b", state="resolved"))
        assert sorted(i.summary for i in repo.all()) == ["a", "b"]

    def test_returns_copies(self, repo):
        new_id = repo.add(make_item())
        repo.get(new_id).summary = "mutated"
        assert repo.get(new_id).summary == "Ship the thing"

    def test_search_treats_wildcards_literally(self, repo):
        repo.add(make_item(summary="plain text", owner="Sam"))
        repo.add(make_item(summary="grew 100% fast", owner="a_b"))
        assert [i.summary for i in repo.search("%")] == ["grew 100% fast"]
        assert [i.summary for i in repo.search("_")] == ["grew 100% fast"]
        assert repo.search("100%x") == []

    def test_search_unicode_case_insensitive_on_owner(self, repo):
        repo.add(make_item(owner="Ünal", summary="x"))
        repo.add(make_item(owner="Sam", summary="y"))
        assert [i.owner for i in repo.search("ünal")] == ["Ünal"]

    def test_search_list_open_all_ordered_by_id(self, repo):
        repo.seed([make_item(id=42, summary="b"), make_item(id=7, summary="a")])
        assert [i.id for i in repo.search("")] == [7, 42]
        assert [i.id for i in repo.list_open()] == [7, 42]
        assert [i.id for i in repo.all()] == [7, 42]
