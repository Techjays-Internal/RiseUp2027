"""Shared contract: every MeetingArchive implementation must pass this (LSP)."""
from datetime import date

import pytest

from standup_copilot.domain.entities.meeting_record import MeetingRecord
from standup_copilot.domain.repositories.meeting_archive import MeetingArchive

T1 = """Maya: Morning all.

Omar: I'm blocked on the Stripe sandbox keys.
Priya: Payments launch is still December 1.
"""
T2 = """Maya: Quick one today.
Omar: Still blocked on Stripe keys, no reply yet.
Priya: We moved the payments launch to December 8.
"""


def record(day: int, transcript: str, slug: str = "acme-standup") -> MeetingRecord:
    return MeetingRecord(meeting_slug=slug, meeting_title="Acme Standup",
                         meeting_date=date(2026, 11, day), transcript=transcript)


class MeetingArchiveContract:
    @pytest.fixture
    def archive(self) -> MeetingArchive:
        raise NotImplementedError

    def test_add_returns_id_and_lists_oldest_first(self, archive):
        assert archive.add(record(9, T2)) == "acme-standup/2026-11-09"
        archive.add(record(2, T1))
        meetings = archive.list_meetings()
        assert [m.id for m in meetings] == ["acme-standup/2026-11-02", "acme-standup/2026-11-09"]
        assert meetings[0].line_count == 3  # blank lines are not lines
        assert meetings[0].speakers == ["Maya", "Omar", "Priya"]

    def test_list_filters(self, archive):
        archive.add(record(2, T1))
        archive.add(record(9, T2))
        archive.add(record(5, T1, slug="other"))
        assert [m.id for m in archive.list_meetings(meeting_slug="other")] == ["other/2026-11-05"]
        since = archive.list_meetings(since=date(2026, 11, 5), until=date(2026, 11, 9))
        assert [m.id for m in since] == ["other/2026-11-05", "acme-standup/2026-11-09"]

    def test_read_numbers_non_empty_lines(self, archive):
        archive.add(record(2, T1))
        lines = archive.read("acme-standup/2026-11-02")
        assert [(ln.line, ln.text) for ln in lines][1] == (
            2, "Omar: I'm blocked on the Stripe sandbox keys.")
        assert [ln.line for ln in archive.read("acme-standup/2026-11-02", 2, 3)] == [2, 3]
        assert archive.read("acme-standup/2026-11-02", 9) == []
        assert archive.read("nope/2026-01-01") is None

    def test_search_finds_lines_case_insensitive(self, archive):
        archive.add(record(2, T1))
        archive.add(record(9, T2))
        hits = archive.search("STRIPE")
        assert {(h.meeting_id, h.line) for h in hits} == {
            ("acme-standup/2026-11-02", 2), ("acme-standup/2026-11-09", 2)}
        assert hits[0].meeting_date in (date(2026, 11, 2), date(2026, 11, 9))

    def test_search_ranks_more_matching_words_first_and_limits(self, archive):
        archive.add(record(2, T1))
        archive.add(record(9, T2))
        hits = archive.search("payments launch moved", limit=1)
        assert len(hits) == 1 and hits[0].meeting_id == "acme-standup/2026-11-09"

    def test_search_is_safe_with_syntax_and_empty(self, archive):
        archive.add(record(2, T1))
        assert archive.search("") == []
        assert archive.search('"*) OR NEAR(') == []
        assert archive.search("stripe AND (keys") != []

    def test_search_slug_filter(self, archive):
        archive.add(record(2, T1))
        archive.add(record(3, T1, slug="other"))
        assert {h.meeting_id for h in archive.search("stripe", meeting_slug="other")} == {
            "other/2026-11-03"}

    def test_add_same_meeting_replaces(self, archive):
        archive.add(record(2, T1))
        archive.add(record(2, "Maya: replaced entirely."))
        assert [ln.text for ln in archive.read("acme-standup/2026-11-02")] == [
            "Maya: replaced entirely."]
        assert archive.search("stripe") == []
        assert len(archive.list_meetings()) == 1
