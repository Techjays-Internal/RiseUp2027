import json
from datetime import date

import pytest
from pydantic import ValidationError

from standup_copilot.data.repositories.in_memory_meeting_archive import InMemoryMeetingArchive
from standup_copilot.domain.entities.meeting_record import speaker_of, split_lines
from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.repositories.agent_engine import AgentRequest
from standup_copilot.domain.repositories.research_engine import (
    ResearchEngine,
    ResearchOutcome,
    ResearchRequest,
)
from standup_copilot.domain.rules.loop_guard import RepeatGuard
from standup_copilot.domain.usecases.archive_meeting import ArchivingRun
from standup_copilot.domain.usecases.report_validator import ReportValidator
from standup_copilot.domain.usecases.research_question import ResearchQuestion
from standup_copilot.domain.usecases.research_tools import (
    MAX_READ_LINES,
    ListMeetingsTool,
    ReadMeetingTool,
    SearchMeetingsTool,
)
from standup_copilot.domain.usecases.toolbox import Toolbox
from tests.contracts.meeting_archive_contract import T1, T2, record
from tests.fakes import RecordingTracer

M1 = "acme-standup/2026-11-02"


@pytest.fixture
def archive():
    a = InMemoryMeetingArchive()
    a.add(record(2, T1))
    a.add(record(9, T2))
    return a


def good_report(**over) -> dict:
    raw = {"answer": "Stripe keys blocked it.", "findings": [{
        "claim": "Omar was blocked on keys",
        "citations": [{"meeting_id": M1, "line": 2, "quote": "blocked on the Stripe sandbox keys"}],
    }]}
    raw.update(over)
    return raw


# -- entities -------------------------------------------------------------

def test_split_lines_and_speaker():
    assert split_lines("a\n\n  b  \n") == ["a", "b"]
    assert speaker_of("Maya: hi") == "Maya"
    assert speaker_of("no speaker here") is None
    assert speaker_of("This is a very long sentence that has: a colon") is None


def test_report_needs_findings_unless_no_record():
    with pytest.raises(ValidationError):
        ResearchReport(question="q", answer="a")
    r = ResearchReport(question="q", answer="Nothing in the meetings.", no_record=True)
    assert r.cited_meetings() == set()


# -- validator ------------------------------------------------------------

def test_validator_accepts_real_citation_with_loose_case_and_quotes(archive):
    raw = good_report()
    raw["findings"][0]["citations"][0]["quote"] = "BLOCKED on the stripe  sandbox keys"
    report, errors = ReportValidator(archive).validate(raw, "why late?")
    assert errors == [] and report.question == "why late?"
    assert report.cited_meetings() == {M1}


@pytest.mark.parametrize("citation, expected", [
    ({"meeting_id": "nope/2026-01-01", "line": 1, "quote": "x"}, "does not exist"),
    ({"meeting_id": M1, "line": 99, "quote": "x"}, "has no line 99"),
    ({"meeting_id": M1, "line": 3, "quote": "blocked on the Stripe"}, "quote not found on line 3"),
])
def test_validator_rejects_invented_citations(archive, citation, expected):
    raw = good_report()
    raw["findings"][0]["citations"] = [citation]
    report, errors = ReportValidator(archive).validate(raw, "q")
    assert report is None and expected in errors[0]


def test_validator_schema_errors_and_schema_hides_question(archive):
    report, errors = ReportValidator(archive).validate({"answer": "x"}, "q")
    assert report is None and errors
    assert "question" not in ReportValidator(archive).schema()["properties"]
    assert "question" not in ReportValidator(archive).schema().get("required", [])
    assert ReportValidator(archive).validate("not a dict", "q")[0] is None  # type: ignore[arg-type]


# -- tools ----------------------------------------------------------------

def run(tool, **args) -> dict:
    return json.loads(Toolbox([tool]).execute(tool.name, args))


def test_list_meetings_tool(archive):
    out = run(ListMeetingsTool(archive), since="2026-11-05")
    assert [m["meeting_id"] for m in out["meetings"]] == ["acme-standup/2026-11-09"]
    assert out["meetings"][0]["speakers"] == ["Maya", "Omar", "Priya"]


def test_search_tool_hits_and_empty_note(archive):
    out = run(SearchMeetingsTool(archive), query="stripe")
    assert {(h["meeting_id"], h["line"]) for h in out["hits"]} == {
        (M1, 2), ("acme-standup/2026-11-09", 2)}
    assert "note" in run(SearchMeetingsTool(archive), query="kubernetes")


def test_read_tool_ranges_and_errors(archive):
    out = run(ReadMeetingTool(archive), meeting_id=M1, start=2, end=2)
    assert out["lines"] == [{"line": 2, "text": "Omar: I'm blocked on the Stripe sandbox keys."}]
    assert "error" in run(ReadMeetingTool(archive), meeting_id="nope")
    assert "error" in run(ReadMeetingTool(archive), meeting_id=M1, start=3, end=2)
    assert "note" in run(ReadMeetingTool(archive), meeting_id=M1, start=50)


def test_read_tool_caps_lines():
    a = InMemoryMeetingArchive()
    a.add(record(2, "\n".join(f"Maya: line {i}" for i in range(200))))
    out = run(ReadMeetingTool(a), meeting_id=M1, start=1, end=500)
    assert len(out["lines"]) == MAX_READ_LINES


# -- loop guard -----------------------------------------------------------

def test_repeat_guard():
    g = RepeatGuard()
    assert g.check("search_meetings", {"query": "a", "limit": 5}) is None
    assert g.check("search_meetings", {"limit": 5, "query": "a"}) is not None  # same args
    assert g.check("search_meetings", {"query": "b"}) is None
    assert g.repeats == 1


# -- archiving run --------------------------------------------------------

class _Inner:
    def __init__(self):
        self.calls = 0

    def execute(self, request):
        self.calls += 1
        return "result"


def test_archiving_run_archives_then_runs():
    a = InMemoryMeetingArchive()
    inner = _Inner()
    out = ArchivingRun(inner, a, "acme-standup").execute(
        AgentRequest("Maya: hello", date(2026, 11, 2)))
    assert out == "result" and inner.calls == 1
    assert [m.id for m in a.list_meetings()] == [M1]


def test_archiving_failure_never_blocks_run():
    class Broken(InMemoryMeetingArchive):
        def add(self, record):
            raise OSError("disk full")

    inner = _Inner()
    assert ArchivingRun(inner, Broken(), "s").execute(
        AgentRequest("Maya: hi", date(2026, 11, 2))) == "result"


# -- use case -------------------------------------------------------------

class _Engine(ResearchEngine):
    def __init__(self, outcome):
        self.outcome = outcome

    def run(self, request, toolbox, validator, tracer):
        return self.outcome


def test_research_question_passes_outcome_through(archive):
    report = ResearchReport(question="q", answer="none", no_record=True)
    uc = ResearchQuestion(_Engine(ResearchOutcome(report, 3, None)), Toolbox([]),
                          ReportValidator(archive), RecordingTracer())
    result = uc.execute(ResearchRequest("q", date(2026, 12, 5)))
    assert result.report is report and result.steps == 3 and result.error is None


def test_research_question_errors(archive):
    uc = ResearchQuestion(_Engine(ResearchOutcome(None, 1, None)), Toolbox([]),
                          ReportValidator(archive), RecordingTracer())
    assert uc.execute(ResearchRequest("q", date(2026, 12, 5))).error == "engine returned no report"
    assert uc.execute(ResearchRequest("  ", date(2026, 12, 5))).error == "question is empty"
