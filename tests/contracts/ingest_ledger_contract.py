"""Shared contract: every IngestLedger implementation must pass this (LSP)."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from standup_copilot.domain.repositories.ingest_ledger import IngestLedger

IST = timezone(timedelta(hours=5, minutes=30))


def rec(ledger: IngestLedger, source_id: str, status: str = "done",
        count_attempt: bool = True, meeting_date: date | None = date(2026, 1, 5),
        email_time: datetime | None = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc),
        detail: str = "", slug: str = "larkspur-standup") -> None:
    ledger.record(source_id, slug, meeting_date, email_time, status, detail, count_attempt)


class IngestLedgerContract:
    """Not collected directly; subclasses provide the ``ledger`` fixture."""

    @pytest.fixture
    def ledger(self) -> IngestLedger:
        raise NotImplementedError("subclasses must provide a ledger fixture")

    def test_record_and_get(self, ledger):
        assert ledger.get("m1") is None
        rec(ledger, "m1", status="failed", detail="boom",
            email_time=datetime(2026, 1, 5, 14, 30, tzinfo=IST))
        got = ledger.get("m1")
        assert got.source_id == "m1"
        assert got.meeting_slug == "larkspur-standup"
        assert got.meeting_date == date(2026, 1, 5)
        assert got.email_time == datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
        assert got.email_time.utcoffset() == timedelta(0)
        assert (got.status, got.attempts, got.detail) == ("failed", 1, "boom")

    def test_record_and_get_without_dates(self, ledger):
        rec(ledger, "m2", status="failed", meeting_date=None, email_time=None, slug="")
        got = ledger.get("m2")
        assert (got.meeting_date, got.email_time, got.meeting_slug) == (None, None, "")

    def test_attempts_increment_only_when_counted(self, ledger):
        rec(ledger, "m1", status="pending", count_attempt=False)
        assert ledger.get("m1").attempts == 0
        rec(ledger, "m1", status="failed", count_attempt=True)
        rec(ledger, "m1", status="failed", count_attempt=True)
        rec(ledger, "m1", status="pending", count_attempt=False)
        got = ledger.get("m1")
        assert (got.status, got.attempts) == ("pending", 2)

    def test_retry_candidates_include_pending_and_failed_under_cap(self, ledger):
        rec(ledger, "done", status="done")
        rec(ledger, "pending", status="pending", count_attempt=False)
        rec(ledger, "failed-once", status="failed")
        for _ in range(3):
            rec(ledger, "failed-capped", status="failed")
        ids = {e.source_id for e in ledger.retry_candidates(max_attempts=3)}
        assert ids == {"pending", "failed-once"}
        ids = {e.source_id for e in ledger.retry_candidates(max_attempts=4)}
        assert ids == {"pending", "failed-once", "failed-capped"}

    def test_reset_failed_zeroes_attempts_returns_count(self, ledger):
        rec(ledger, "a", status="failed")
        for _ in range(3):
            rec(ledger, "b", status="failed")
        rec(ledger, "c", status="done")
        rec(ledger, "p", status="pending", count_attempt=False)
        assert ledger.reset_failed() == 2
        assert ledger.get("a").attempts == 0
        assert ledger.get("b").attempts == 0
        assert ledger.get("b").status == "failed"
        assert ledger.get("c").attempts == 1
        ids = {e.source_id for e in ledger.retry_candidates(max_attempts=3)}
        assert ids == {"a", "b", "p"}

    def test_done_ids_and_latest_done_date(self, ledger):
        assert ledger.done_ids() == set()
        assert ledger.latest_done_date() is None
        rec(ledger, "a", status="done", meeting_date=date(2026, 1, 5))
        rec(ledger, "b", status="done", meeting_date=date(2026, 1, 7))
        rec(ledger, "c", status="failed", meeting_date=date(2026, 1, 9))
        assert ledger.done_ids() == {"a", "b"}
        assert ledger.latest_done_date() == date(2026, 1, 7)

    def test_upsert_keeps_single_row(self, ledger):
        rec(ledger, "m1", status="failed", detail="first", slug="old")
        rec(ledger, "m1", status="done", detail="second", slug="new")
        assert ledger.done_ids() == {"m1"}
        assert ledger.retry_candidates(max_attempts=99) == []
        got = ledger.get("m1")
        assert (got.status, got.detail, got.meeting_slug, got.attempts) == (
            "done", "second", "new", 2)

    def test_capped_ids_are_failed_at_or_over_cap(self, ledger):
        assert ledger.capped_ids(max_attempts=3) == set()
        rec(ledger, "once", status="failed")
        for _ in range(3):
            rec(ledger, "capped", status="failed")
        for _ in range(3):
            rec(ledger, "done", status="done")
        for _ in range(3):
            rec(ledger, "pending", status="pending")
        assert ledger.capped_ids(max_attempts=3) == {"capped"}
        assert ledger.capped_ids(max_attempts=1) == {"once", "capped"}
        ledger.reset_failed()
        assert ledger.capped_ids(max_attempts=1) == set()

    # --- final fix wave: field preservation, doc ids, outage retries ----------

    def test_record_never_blanks_stored_fields(self, ledger):
        rec(ledger, "m1", status="pending", count_attempt=False)
        ledger.record("m1", "", None, None, "pending", "offline", False)
        got = ledger.get("m1")
        assert got.meeting_slug == "larkspur-standup"
        assert got.meeting_date == date(2026, 1, 5)
        assert got.email_time == datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
        assert (got.status, got.detail, got.attempts) == ("pending", "offline", 0)

    def test_doc_id_stored_preserved_and_listed_when_done(self, ledger):
        assert ledger.done_doc_ids() == set()
        ledger.record("m1", "s", date(2026, 1, 5), None, "failed", "x", True, doc_id="DOC1")
        assert ledger.get("m1").doc_id == "DOC1"
        assert ledger.done_doc_ids() == set()
        ledger.record("m1", "s", date(2026, 1, 5), None, "done", "", True)
        assert ledger.get("m1").doc_id == "DOC1"  # empty doc_id never blanks it
        assert ledger.done_doc_ids() == {"DOC1"}
        rec(ledger, "m2", status="done")  # no doc id: not listed
        assert ledger.done_doc_ids() == {"DOC1"}

    def test_doc_id_defaults_to_empty(self, ledger):
        rec(ledger, "m1")
        assert ledger.get("m1").doc_id == ""

    def test_outage_retries_counted_separately(self, ledger):
        rec(ledger, "m1", status="failed", count_attempt=False)
        assert ledger.get("m1").outage_retries == 0
        ledger.record("m1", "s", None, None, "failed", "down", False, count_outage=True)
        ledger.record("m1", "s", None, None, "failed", "down", False, count_outage=True)
        got = ledger.get("m1")
        assert (got.attempts, got.outage_retries) == (0, 2)
        rec(ledger, "m1", status="failed")
        assert ledger.get("m1").outage_retries == 2
        ledger.reset_failed()
        assert ledger.get("m1").outage_retries == 0

    def test_settle_prefix_only_touches_open_rows_with_prefix(self, ledger):
        rec(ledger, "k1:a", status="pending", count_attempt=False)
        rec(ledger, "k1:b", status="failed")
        rec(ledger, "k1:c", status="done", detail="x")
        rec(ledger, "k2:d", status="failed")
        assert ledger.settle_prefix("k1:", "account disconnected") == 2
        for sid in ("k1:a", "k1:b"):
            got = ledger.get(sid)
            assert (got.status, got.detail) == ("done", "account disconnected")
        assert ledger.get("k1:a").attempts == 0
        assert ledger.get("k1:b").attempts == 1
        assert ledger.get("k1:c").detail == "x"
        assert ledger.get("k2:d").status == "failed"

    def test_settled_rows_do_not_count_as_processed(self, ledger):
        ledger.record("k1:a", "s", date(2026, 1, 5), None, "pending", "", False, doc_id="D1")
        ledger.record("k1:b", "s", date(2026, 1, 6), None, "failed", "boom", True, doc_id="D2")
        ledger.record("k1:c", "s", date(2026, 1, 7), None, "done", "", True, doc_id="D3")
        assert ledger.settle_prefix("k1:", "account disconnected") == 2
        assert ledger.done_doc_ids() == {"D3"}
        assert ledger.done_meetings() == {("s", date(2026, 1, 7)): {"k1:c"}}
        for sid in ("k1:a", "k1:b"):
            got = ledger.get(sid)
            assert (got.doc_id, got.meeting_slug) == ("", "")
        assert ledger.get("k1:c").doc_id == "D3"

    def test_settle_prefix_is_literal(self, ledger):
        rec(ledger, "a_b:1", status="failed")
        rec(ledger, "axb:1", status="failed")
        rec(ledger, "100%:1", status="failed")
        rec(ledger, "100x:1", status="failed")
        assert ledger.settle_prefix("a_b:", "d") == 1
        assert ledger.settle_prefix("100%", "d") == 1
        assert ledger.get("axb:1").status == "failed"
        assert ledger.get("100x:1").status == "failed"

    def test_prefix_bare_ids_renames_only_bare(self, ledger):
        rec(ledger, "m1", status="failed", detail="boom", slug="s",
            meeting_date=date(2026, 2, 1))
        rec(ledger, "k1:m2")
        before = ledger.get("m1")
        assert ledger.prefix_bare_ids("k9:") == 1
        got = ledger.get("k9:m1")
        assert got == replace(before, source_id="k9:m1")
        assert ledger.get("m1") is None
        assert ledger.get("k1:m2") is not None
        assert ledger.prefix_bare_ids("k9:") == 0

    def test_has_prefix(self, ledger):
        assert ledger.has_prefix("k1:") is False
        rec(ledger, "k1:a")
        assert ledger.has_prefix("k1:") is True
        assert ledger.has_prefix("k2:") is False

    def test_done_meetings_groups_by_slug_and_date(self, ledger):
        rec(ledger, "a", slug="s", meeting_date=date(2026, 1, 5))
        rec(ledger, "b", slug="s", meeting_date=date(2026, 1, 5))
        rec(ledger, "c", slug="s", meeting_date=date(2026, 1, 6))
        rec(ledger, "f", status="failed", slug="s", meeting_date=date(2026, 1, 5))
        rec(ledger, "n", slug="", meeting_date=date(2026, 1, 5))
        rec(ledger, "u", slug="s", meeting_date=None)
        assert ledger.done_meetings() == {
            ("s", date(2026, 1, 5)): {"a", "b"},
            ("s", date(2026, 1, 6)): {"c"},
        }
