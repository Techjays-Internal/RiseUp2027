from datetime import date

import pytest
from pydantic import ValidationError

from standup_copilot.data.repositories.in_memory_meeting_archive import InMemoryMeetingArchive
from standup_copilot.domain.entities.brief import MAX_FLAGS, BriefFlag, StandupBrief
from standup_copilot.domain.rules.brief_question import brief_question
from standup_copilot.domain.usecases.prepare_brief import DEFAULT_BRIEF_STEPS, PrepareBrief
from standup_copilot.domain.usecases.report_validator import ReportValidator
from standup_copilot.domain.usecases.research_question import ResearchResult
from tests.contracts.meeting_archive_contract import T1, T2, record

M1, M2 = "acme-standup/2026-11-02", "acme-standup/2026-11-09"
DAY = date(2026, 11, 21)


def cite(mid, line, quote):
    return {"meeting_id": mid, "line": line, "quote": quote}


SLIP = {"kind": "slipped_date", "claim": "Launch moved from Dec 1 to Dec 8",
        "citations": [cite(M1, 3, "still December 1"), cite(M2, 3, "to December 8")]}


@pytest.fixture
def archive():
    a = InMemoryMeetingArchive()
    a.add(record(2, T1))
    a.add(record(9, T2))
    return a


def test_flag_must_cite_two_meetings():
    BriefFlag.model_validate(SLIP)
    one_meeting = {**SLIP, "citations": [cite(M1, 3, "a"), cite(M1, 2, "b")]}
    with pytest.raises(ValidationError, match="two different meetings"):
        BriefFlag.model_validate(one_meeting)
    with pytest.raises(ValidationError):
        BriefFlag.model_validate({**SLIP, "kind": "gossip"})


def test_brief_caps_flags_and_allows_nothing_to_flag():
    with pytest.raises(ValidationError):
        StandupBrief(question="q", answer="a", findings=[SLIP] * (MAX_FLAGS + 1))
    assert StandupBrief(question="q", answer="All clear.", no_record=True).findings == []


def test_validator_checks_brief_shape_and_quotes(archive):
    v = ReportValidator(archive, StandupBrief)
    assert "kind" in str(v.schema())
    brief, errors = v.validate({"answer": "One slip.", "findings": [SLIP]}, "q")
    assert errors == [] and isinstance(brief, StandupBrief)
    assert brief.findings[0].kind == "slipped_date"

    fake = {**SLIP, "citations": [cite(M1, 3, "still December 1"), cite(M2, 3, "to January 9")]}
    brief, errors = v.validate({"answer": "x", "findings": [fake]}, "q")
    assert brief is None and "quote not found" in errors[0]
    brief, errors = v.validate({"answer": "x", "findings": [{**SLIP, "kind": None}]}, "q")
    assert brief is None and errors


def test_brief_question_scopes_series_and_date():
    q = brief_question("acme-standup", DAY)
    assert "slug='acme-standup'" in q and "2026-11-21" in q
    for kind in ("slipped_date", "reversed_decision", "unowned_work", "repeat_promise"):
        assert kind in q


class _Research:
    def __init__(self):
        self.requests = []

    def execute(self, request):
        self.requests.append(request)
        return ResearchResult(None, error="stub")


def test_prepare_brief_builds_request():
    research = _Research()
    PrepareBrief(research).execute(" acme-standup ", DAY)
    req = research.requests[0]
    assert req.today == DAY and req.max_steps == DEFAULT_BRIEF_STEPS
    assert req.question == brief_question("acme-standup", DAY)
    assert PrepareBrief(research).execute("  ", DAY).error == "meeting series is empty"
    assert len(research.requests) == 1
