from datetime import date

from standup_copilot.domain.entities.eval_case import EvalCase, ExpectedItem
from standup_copilot.domain.entities.extraction import ExtractedItem, Extraction
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.eval_case_source import EvalCaseSource
from standup_copilot.domain.usecases.grade_extraction import GradeExtraction
from standup_copilot.domain.usecases.process_transcript import RunResult
from standup_copilot.domain.usecases.run_eval_suite import RunEvalSuite

MEETING = date(2026, 12, 1)


def _case(cid: str, seed=None) -> EvalCase:
    return EvalCase(
        id=cid, meeting_date=MEETING, category="missed-item", transcript=f"t-{cid}",
        seed=seed or [],
        items=[ExpectedItem(type="action", owner="Maya")],
    )


class FakeSource(EvalCaseSource):
    def __init__(self, cases):
        self.cases = cases
        self.only = "unset"

    def load(self, only=None):
        self.only = only
        return self.cases


class FakeRunner:
    """Stands in for ProcessTranscript; the reader is the tracker it was built with."""

    def __init__(self, extraction, raises=None):
        self.extraction = extraction
        self.raises = raises
        self.requests = []
        self.trace_location = "traces/fake.jsonl"

    def execute(self, request):
        self.requests.append(request)
        if self.raises:
            raise self.raises
        return RunResult(extraction=self.extraction, steps=2)


class FakeReader:
    def __init__(self, items):
        self._items = items

    def all(self):
        return self._items


def _extraction(owner="Maya") -> Extraction:
    return Extraction(meeting_date=MEETING, items=[ExtractedItem(
        type="action", summary="Do it", owner=owner, due_date=None,
        source_quote="do it", status="new")])


def test_suite_uses_fresh_tracker_per_case():
    seeds = [[TrackerItem(id=1, type="action", summary="s", owner="A", state="open",
                          first_seen=MEETING, last_seen=MEETING,
                          source_quote="q", meeting_date=MEETING)], []]
    cases = [_case("a", seeds[0]), _case("b", seeds[1])]
    calls = []

    def make_run(case):
        reader = FakeReader(list(case.seed))  # a brand-new tracker per call
        calls.append((case.id, reader))
        return FakeRunner(_extraction()), reader

    suite = RunEvalSuite(FakeSource(cases), make_run, GradeExtraction())
    suite.execute("raw", "m")

    assert [c for c, _ in calls] == ["a", "b"]
    assert calls[0][1] is not calls[1][1]
    assert len(calls[0][1].all()) == 1 and calls[1][1].all() == []


def test_suite_continues_after_case_exception():
    cases = [_case("a"), _case("b"), _case("c")]

    def make_run(case):
        if case.id == "b":
            raise RuntimeError("gateway down")
        return FakeRunner(_extraction()), FakeReader([])

    result = RunEvalSuite(FakeSource(cases), make_run, GradeExtraction()).execute("raw", "m")

    assert len(result.results) == 3
    assert result.errored == 1
    assert result.results[1].verdict == "error"
    assert "gateway down" in result.results[1].reasons[0]
    assert result.results[2].verdict == "pass"


def test_suite_counts_and_pass_rate():
    cases = [_case("a"), _case("b"), _case("c"), _case("d")]
    owners = {"a": "Maya", "b": "Maya", "c": "Zed"}

    def make_run(case):
        if case.id == "d":
            raise ValueError("boom")
        return FakeRunner(_extraction(owners[case.id])), FakeReader([])

    source = FakeSource(cases)
    result = RunEvalSuite(source, make_run, GradeExtraction()).execute(
        "langgraph", "gpt-x", only=["a"])

    assert (result.passed, result.failed, result.errored) == (2, 1, 1)
    assert result.pass_rate == 0.5
    assert (result.engine, result.model) == ("langgraph", "gpt-x")
    assert source.only == ["a"]


def test_suite_reports_progress_and_builds_request():
    runner = FakeRunner(_extraction())
    seen = []
    suite = RunEvalSuite(FakeSource([_case("a"), _case("b")]),
                         lambda case: (runner, FakeReader([])), GradeExtraction())

    suite.execute("raw", "m", on_case_start=lambda i, n, cid: seen.append((i, n, cid)))

    assert seen == [(1, 2, "a"), (2, 2, "b")]
    assert runner.requests[0].transcript == "t-a"
    assert runner.requests[0].meeting_date == MEETING


def test_empty_suite_has_zero_pass_rate():
    result = RunEvalSuite(FakeSource([]), lambda c: None, GradeExtraction()).execute("raw", "m")
    assert result.results == [] and result.pass_rate == 0.0


def test_error_from_execute_keeps_trace_location():
    runner = FakeRunner(None, raises=RuntimeError("gateway down"))
    suite = RunEvalSuite(FakeSource([_case("a")]),
                         lambda case: (runner, FakeReader([])), GradeExtraction())

    result = suite.execute("raw", "m").results[0]

    assert result.verdict == "error" and "gateway down" in result.reasons[0]
    assert result.trace_location == "traces/fake.jsonl"


def test_error_from_make_run_has_no_trace_location():
    def make_run(case):
        raise RuntimeError("db locked")

    result = RunEvalSuite(FakeSource([_case("a")]), make_run, GradeExtraction()).execute(
        "raw", "m").results[0]
    assert result.verdict == "error" and result.trace_location is None
