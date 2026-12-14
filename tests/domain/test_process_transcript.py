from datetime import date

from standup_copilot.data.repositories.in_memory_tracker_repository import (
    InMemoryTrackerRepository,
)
from standup_copilot.domain.entities.extraction import ExtractedItem, Extraction
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.agent_engine import (
    AgentEngine,
    AgentOutcome,
    AgentRequest,
)
from standup_copilot.domain.usecases.list_items import ListItems
from standup_copilot.domain.usecases.process_transcript import ProcessTranscript, RunResult
from standup_copilot.domain.usecases.submission_validator import SubmissionValidator
from standup_copilot.domain.usecases.toolbox import Toolbox
from tests.fakes import RecordingTracer

MEETING = date(2026, 12, 1)
EMPTY_WRITES = {"inserted": [], "updated": [], "resolved": [], "proposed": []}


class FakeEngine(AgentEngine):
    def __init__(self, outcome: AgentOutcome) -> None:
        self.outcome = outcome
        self.calls = []

    def run(self, request, toolbox, validator, tracer):
        self.calls.append((request, toolbox, validator, tracer))
        return self.outcome


def _seeded_repo():
    repo = InMemoryTrackerRepository()
    old = date(2026, 11, 30)
    common = dict(state="open", first_seen=old, last_seen=old, meeting_date=old)
    repo.seed([
        TrackerItem(id=1, type="blocker", summary="Deploy blocked on review", owner="Ben",
                    source_quote="blocked on review", **common),
        TrackerItem(id=2, type="action", summary="Fix login", owner="Ana",
                    due_date="2026-12-04", source_quote="fix login", **common),
    ])
    return repo


def _use_case(repo, outcome):
    engine = FakeEngine(outcome)
    tracer = RecordingTracer()
    uc = ProcessTranscript(engine, Toolbox([]), SubmissionValidator(repo), repo, repo, tracer)
    return uc, engine, tracer


def _item(**kw):
    d = dict(type="action", summary="Write docs", owner="Cy", due_date="unknown",
             source_quote="write docs", status="new")
    d.update(kw)
    return ExtractedItem(**d)


def test_process_transcript_writes_new_update_resolved():
    repo = _seeded_repo()
    extraction = Extraction(meeting_date=MEETING, items=[
        _item(),
        _item(summary="Fix login and SSO", owner="unknown", source_quote="login and SSO",
              status="update", tracker_id=2),
        _item(type="blocker", summary="Review done", due_date=None, owner="Ben",
              source_quote="review done", status="resolved", tracker_id=1),
    ])
    uc, engine, tracer = _use_case(repo, AgentOutcome(extraction, steps=4, error=None))
    request = AgentRequest("transcript", MEETING)

    result = uc.execute(request)

    assert isinstance(result, RunResult)
    assert result.writes == {"inserted": [3], "updated": [2], "resolved": [1], "proposed": []}
    assert result.error is None and result.steps == 4
    assert result.extraction is extraction
    assert result.trace_location == "memory"
    assert engine.calls[0][0] is request and engine.calls[0][3] is tracer
    new = repo.get(3)
    assert (new.summary, new.state, new.first_seen) == ("Write docs", "open", MEETING)
    upd = repo.get(2)
    assert (upd.summary, upd.owner, upd.due_date, upd.last_seen) == (
        "Fix login and SSO", "Ana", "2026-12-04", MEETING)
    res = repo.get(1)
    assert (res.state, res.last_seen) == ("resolved", MEETING)
    assert (res.closed_on, res.closed_by, res.closed_quote) == (MEETING, "agent", "review done")


def test_process_transcript_error_writes_nothing():
    repo = _seeded_repo()
    before = repo.all()
    uc, _, _ = _use_case(repo, AgentOutcome(None, steps=12, error="max_steps reached"))
    result = uc.execute(AgentRequest("t", MEETING))
    assert result.error == "max_steps reached"
    assert result.extraction is None and result.steps == 12
    assert result.writes == EMPTY_WRITES
    assert repo.all() == before


def test_process_transcript_empty_extraction_writes_nothing():
    repo = _seeded_repo()
    before = repo.all()
    uc, _, _ = _use_case(repo, AgentOutcome(Extraction(meeting_date=MEETING, items=[]),
                                            steps=1, error=None))
    result = uc.execute(AgentRequest("t", MEETING))
    assert result.error is None
    assert result.writes == EMPTY_WRITES
    assert repo.all() == before


def test_process_transcript_write_failure_stops_and_reports():
    repo = _seeded_repo()
    extraction = Extraction(meeting_date=MEETING, items=[
        _item(),
        _item(status="update", tracker_id=99),
        _item(summary="never written", source_quote="x"),
    ])
    uc, _, _ = _use_case(repo, AgentOutcome(extraction, steps=2, error=None))
    result = uc.execute(AgentRequest("t", MEETING))
    assert result.error.startswith("tracker write failed: ")
    assert "99" in result.error
    assert result.writes == {"inserted": [3], "updated": [], "resolved": [], "proposed": []}
    assert len(repo.all()) == 3


def test_process_transcript_writer_runtime_error_is_reported():
    class FlakyRepo(InMemoryTrackerRepository):
        def save(self, item):
            raise RuntimeError("disk full")

    repo = FlakyRepo()
    repo.seed(_seeded_repo().all())
    extraction = Extraction(meeting_date=MEETING, items=[
        _item(),
        _item(status="update", tracker_id=2),
        _item(summary="never written", source_quote="x"),
    ])
    uc, _, _ = _use_case(repo, AgentOutcome(extraction, steps=2, error=None))
    result = uc.execute(AgentRequest("t", MEETING))
    assert result.error.startswith("tracker write failed")
    assert "disk full" in result.error
    assert result.writes == {"inserted": [3], "updated": [], "resolved": [], "proposed": []}
    assert [i.id for i in repo.all()] == [1, 2, 3]


def test_process_transcript_missing_extraction_without_error_is_an_error():
    repo = _seeded_repo()
    uc, _, _ = _use_case(repo, AgentOutcome(None, steps=1, error=None))
    result = uc.execute(AgentRequest("t", MEETING))
    assert result.error and result.writes == EMPTY_WRITES


def test_list_items_open_only_and_all():
    repo = _seeded_repo()
    repo.save(repo.get(1).model_copy(update={"state": "resolved"}))
    assert [i.id for i in ListItems(repo).execute(open_only=True)] == [2]
    assert [i.id for i in ListItems(repo).execute(open_only=False)] == [1, 2]


def test_process_transcript_reports_trace_summary():
    repo = _seeded_repo()
    extraction = Extraction(meeting_date=MEETING, items=[_item()])
    uc, _, tracer = _use_case(repo, AgentOutcome(extraction, steps=1, error=None))
    tracer.log("model", "m", None, None, tokens_in=7, tokens_out=3, latency_ms=11)

    result = uc.execute(AgentRequest("transcript", MEETING))

    assert result.trace_summary == tracer.summary()
    assert result.trace_summary["tokens_in"] == 7


def test_process_transcript_reports_trace_summary_on_engine_error():
    repo = _seeded_repo()
    uc, _, tracer = _use_case(repo, AgentOutcome(None, steps=1, error="model unavailable: x"))
    tracer.log("error", "model", None, None, error="x")

    result = uc.execute(AgentRequest("transcript", MEETING))

    assert result.error == "model unavailable: x"
    assert result.trace_summary["steps"] == 2  # the model error, then the run's outcome
    assert tracer.entries[-1] == dict(kind="error", name="run", input=None, output=None,
                                      tokens_in=None, tokens_out=None, latency_ms=None,
                                      error="model unavailable: x")


class BrokenSummaryTracer(RecordingTracer):
    def summary(self) -> dict:
        raise OSError("trace file vanished")


def test_tracer_summary_failure_never_turns_writes_into_failure():
    repo = _seeded_repo()
    extraction = Extraction(meeting_date=MEETING, items=[_item()])
    engine = FakeEngine(AgentOutcome(extraction, steps=2, error=None))
    uc = ProcessTranscript(engine, Toolbox([]), SubmissionValidator(repo), repo, repo,
                           BrokenSummaryTracer())
    result = uc.execute(AgentRequest("transcript", MEETING))
    assert result.error is None
    assert result.writes["inserted"] == [3]
    assert result.trace_summary == {}
    assert repo.get(3).summary == "Write docs"


def test_with_confirm_closes_the_agent_only_proposes_and_the_owner_decides():
    from datetime import datetime

    from standup_copilot.domain.entities.feedback import FeedbackEvent
    from standup_copilot.domain.repositories.feedback_log import FeedbackLog
    from standup_copilot.domain.usecases.review_close import ReviewClose

    class Log(FeedbackLog):
        def __init__(self):
            self.items: list[FeedbackEvent] = []

        def record(self, event):
            self.items.append(event)

        def events(self):
            return list(self.items)

    repo = _seeded_repo()
    extraction = Extraction(meeting_date=MEETING, items=[
        _item(type="blocker", summary="Review done", due_date=None, owner="Ben",
              source_quote="review is done", status="resolved", tracker_id=1),
        _item(type="action", summary="Fix login", due_date="2026-12-04", owner="Ana",
              source_quote="login is fixed", status="resolved", tracker_id=2)])
    uc = ProcessTranscript(FakeEngine(AgentOutcome(extraction, 2, None)), Toolbox([]),
                           SubmissionValidator(repo), repo, repo, RecordingTracer(),
                           confirm_closes=True)
    result = uc.execute(AgentRequest("t", MEETING))
    assert result.writes["proposed"] == [1, 2] and result.writes["resolved"] == []
    blocker = repo.get(1)
    assert blocker.state == "open" and blocker.awaiting_ok
    assert (blocker.proposed_close, blocker.proposed_on) == ("review is done", MEETING)

    log = Log()
    at = datetime(2026, 12, 2, 9, 0)
    review = ReviewClose("acme-standup", repo, repo, log, now=lambda: at)
    review.execute(1, accept=True)
    review.execute(2, accept=False)
    closed, kept = repo.get(1), repo.get(2)
    assert (closed.state, closed.closed_by, closed.closed_on, closed.closed_quote) == (
        "resolved", "agent", MEETING, "review is done")
    assert not closed.awaiting_ok and kept.state == "open" and not kept.awaiting_ok
    assert [(e.action, e.item_id, e.quote, e.meeting) for e in log.items] == [
        ("accept_close", 1, "review is done", "acme-standup"),
        ("reject_close", 2, "login is fixed", "acme-standup")]

    import pytest
    with pytest.raises(ValueError, match="no close waiting"):
        review.execute(2, accept=True)
    with pytest.raises(KeyError):
        review.execute(99, accept=True)
