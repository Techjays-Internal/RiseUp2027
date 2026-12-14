from datetime import date, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from standup_copilot.domain.entities.ingest_report import IngestLine, IngestReport
from standup_copilot.domain.entities.meeting_transcript import FetchProblem, MeetingTranscript


def _make(**over):
    base = dict(
        source_id="m1",
        meeting_title="Larkspur Standup",
        meeting_date=date(2026, 1, 5),
        email_time=datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc),
        transcript="Ana: shipping the Larkspur beta.",
        doc_url="https://example.invalid/doc",
    )
    base.update(over)
    return MeetingTranscript(**base)


def test_meeting_transcript_rejects_empty_transcript():
    with pytest.raises(ValidationError):
        _make(transcript="")


def test_meeting_transcript_requires_aware_email_time():
    with pytest.raises(ValidationError):
        _make(email_time=datetime(2026, 1, 5, 9, 0))


def _line(outcome):
    return IngestLine(
        source_id="x", meeting_slug="s", meeting_title="T",
        meeting_date=date(2026, 1, 5), outcome=outcome,
        writes={}, error=None, trace_location=None,
    )


def test_ingest_report_counts():
    r = IngestReport(
        lines=[_line("processed"), _line("processed"), _line("failed"),
               _line("pending"), _line("skipped"), _line("would_process")],
        filtered=3,
    )
    assert (r.processed, r.failed, r.pending, r.skipped) == (2, 1, 1, 1)
    assert r.filtered == 3


def test_email_time_normalised_to_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    t = _make(email_time=datetime(2026, 1, 5, 14, 30, tzinfo=ist))
    assert t.email_time == datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
    assert t.email_time.tzinfo == timezone.utc


def test_fetch_problem_email_time_normalised_to_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    p = FetchProblem(
        source_id="m1", meeting_title="Larkspur Standup", meeting_date=None,
        email_time=datetime(2026, 1, 5, 14, 30, tzinfo=ist),
        kind="no_transcript", reason="r",
    )
    assert p.email_time == datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
    assert p.email_time.tzinfo == timezone.utc


def test_fetch_problem_allows_missing_email_time_but_rejects_naive():
    p = FetchProblem(source_id="m1", meeting_title="", meeting_date=None,
                     email_time=None, kind="unparseable", reason="r")
    assert p.email_time is None
    with pytest.raises(ValidationError):
        FetchProblem(source_id="m1", meeting_title="", meeting_date=None,
                     email_time=datetime(2026, 1, 5, 9, 0),
                     kind="unparseable", reason="r")


# --- final fix wave ------------------------------------------------------------

@pytest.mark.parametrize("url, expected", [
    ("https://docs.google.com/document/d/DOC_a-1", "DOC_a-1"),
    ("https://docs.google.com/document/u/1/d/DOCb/edit?tab=t.0", "DOCb"),
    ("https://example.invalid/doc", ""),
])
def test_meeting_transcript_doc_id_derived_from_url(url, expected):
    t = _make(doc_url=url)
    assert t.doc_id == expected and t.doc_url == url


def test_fetch_problem_accepts_unavailable_kind():
    p = FetchProblem(source_id="m1", meeting_title="", meeting_date=None, email_time=None,
                     kind="unavailable", reason="OSError: offline")
    assert p.kind == "unavailable"


def test_fetch_result_filtered_ids_default_empty():
    from standup_copilot.domain.entities.meeting_transcript import FetchResult
    assert FetchResult().filtered_ids == []
    assert FetchResult(filtered_ids=["x"]).filtered_ids == ["x"]
