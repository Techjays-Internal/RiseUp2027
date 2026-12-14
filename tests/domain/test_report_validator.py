from datetime import date

from standup_copilot.data.repositories.in_memory_meeting_archive import InMemoryMeetingArchive
from standup_copilot.domain.entities.meeting_record import MeetingRecord
from standup_copilot.domain.usecases.report_validator import ReportValidator


def test_no_record_with_citations_is_a_contradiction_sent_back():
    """Week 3 improvement 2 (dev r12): the answer was right and cited a meeting, but the
    report also claimed the archive holds no record."""
    archive = InMemoryMeetingArchive()
    archive.add(MeetingRecord(meeting_slug="s", meeting_title="S", meeting_date=date(2026, 11, 6),
                              transcript="Leo: I can't take load testing, I'm on the pipeline."))
    raw = {"answer": "Leo never took it on; he declined.", "no_record": True,
           "findings": [{"claim": "Leo declined load testing",
                         "citations": [{"meeting_id": "s/2026-11-06", "line": 1,
                                        "quote": "I can't take load testing"}]}]}
    report, errors = ReportValidator(archive).validate(raw, "When did Leo take it on?")
    assert report is None
    assert errors == ["no_record is true but the report cites meetings: set no_record to "
                      "false when the meetings answer the question (even when the answer is "
                      "'no' or 'never'); use no_record only when they hold nothing on it"]
    raw["no_record"] = False
    assert ReportValidator(archive).validate(raw, "When did Leo take it on?")[1] == []
