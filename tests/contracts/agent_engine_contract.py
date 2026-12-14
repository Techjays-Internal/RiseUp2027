"""Shared contract: every AgentEngine implementation must pass this (LSP).

Scripts are written in engine-neutral steps (``Call`` / ``Fail``); each
subclass encodes them for its own transport and builds the engine.
"""
from dataclasses import dataclass, field
from datetime import date

from standup_copilot.data.repositories.in_memory_tracker_repository import (
    InMemoryTrackerRepository,
)
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.agent_engine import AgentEngine, AgentRequest
from standup_copilot.domain.usecases.submission_validator import (
    SUBMIT_TOOL_NAME,
    SubmissionValidator,
)
from standup_copilot.domain.usecases.toolbox import Toolbox
from standup_copilot.domain.usecases.tools import (
    ListOpenItemsTool,
    ResolveDateTool,
    SearchTrackerTool,
    Tool,
)
from tests.fakes import RecordingTracer

TRANSCRIPT = (
    "Ana: I will fix login by Friday.\n"
    "Ben: The deploy is still blocked on the security review."
)
MEETING_DATE = date(2026, 12, 1)


@dataclass(frozen=True)
class Call:
    """The model calls tool ``name`` with ``args``."""
    name: str
    args: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Fail:
    """The transport fails (connection error) on this model call."""


def submit(*items: dict) -> Call:
    return Call(SUBMIT_TOOL_NAME, {"meeting_date": MEETING_DATE.isoformat(), "items": list(items)})


def action_item(**kw) -> dict:
    d = {"type": "action", "summary": "Fix login", "owner": "Ana",
         "due_date": "2026-12-04", "source_quote": "I will fix login by Friday",
         "status": "new"}
    d.update(kw)
    return d


def make_world():
    repo = InMemoryTrackerRepository()
    repo.seed([TrackerItem(
        id=1, type="blocker", summary="Deploy blocked on security review",
        owner="Ben", state="open", first_seen=date(2026, 11, 30),
        last_seen=date(2026, 11, 30), source_quote="blocked on security review",
        meeting_date=date(2026, 11, 30),
    )])
    toolbox = Toolbox([SearchTrackerTool(repo), ListOpenItemsTool(repo), ResolveDateTool()])
    return repo, toolbox, SubmissionValidator(repo)


class AgentEngineContract:
    """Not collected directly; subclasses implement ``make_engine`` and
    ``sent_messages``."""

    def make_engine(self, script: list) -> AgentEngine:
        raise NotImplementedError("subclasses must build an engine from the script")

    def sent_messages(self) -> list[list[dict]]:
        """The ``messages`` list of each model request, in order."""
        raise NotImplementedError("subclasses must expose the sent messages")

    def _run(self, script, max_steps=12):
        _, toolbox, validator = make_world()
        tracer = RecordingTracer()
        engine = self.make_engine(script)
        outcome = engine.run(
            AgentRequest(TRANSCRIPT, MEETING_DATE, max_steps=max_steps),
            toolbox, validator, tracer,
        )
        return outcome, tracer

    @staticmethod
    def _content(message: dict) -> str:
        return message.get("content") or ""

    def test_search_then_submit_returns_extraction(self):
        outcome, tracer = self._run([
            Call("search_tracker", {"query": "login"}),
            submit(action_item()),
        ])
        assert outcome.error is None
        assert outcome.steps == 2
        assert [i.summary for i in outcome.extraction.items] == ["Fix login"]
        assert any(e["kind"] == "tool" and e["name"] == "search_tracker"
                   for e in tracer.entries)
        assert sum(e["kind"] == "model" for e in tracer.entries) == 2

    def test_a_dead_tool_and_malformed_tool_output_do_not_stop_the_run(self):
        """Week 2 chaos check: one tool crashes, another returns data that cannot be
        serialised. Both reach the model as an error it can act on, and the run still
        ends with a valid submission."""
        from pydantic import BaseModel

        class NoArgs(BaseModel):
            pass

        class Dead(Tool):
            name = "search_tracker"
            description = "Search the tracker (the backing store is down)."
            args_model = NoArgs

            def run(self, args):
                raise ConnectionError("tracker database unreachable")

        class Garbled(Tool):
            name = "list_open_items"
            description = "List open items (returns garbage)."
            args_model = NoArgs

            def run(self, args):
                return {"items": {object()}}  # not JSON-serialisable

        repo, _, validator = make_world()
        tracer = RecordingTracer()
        engine = self.make_engine([Call("search_tracker"), Call("list_open_items"),
                                   submit(action_item())])
        outcome = engine.run(AgentRequest(TRANSCRIPT, MEETING_DATE, max_steps=12),
                             Toolbox([Dead(), Garbled(), ResolveDateTool()]), validator, tracer)
        assert outcome.error is None and [i.summary for i in outcome.extraction.items] == [
            "Fix login"]
        sent = " ".join(self._content(m) for m in self.sent_messages()[-1])
        assert "ConnectionError: tracker database unreachable" in sent
        assert "list_open_items: TypeError" in sent

    def test_a_repeated_identical_tool_call_is_refused(self):
        """Loop detection: the same tool with the same arguments runs once; the
        repeat is refused with a message the model can act on, and the run goes on."""
        outcome, tracer = self._run([Call("search_tracker", {"query": "login"}),
                                     Call("search_tracker", {"query": "login"}),
                                     Call("search_tracker", {"query": "deploy"}),
                                     submit(action_item())])
        assert outcome.error is None and outcome.extraction is not None
        tools = [e for e in tracer.entries if e["kind"] == "tool"]
        assert [("repeated call" in str(e["output"])) for e in tools] == [False, True, False]
        assert "repeated call: search_tracker" in " ".join(
            self._content(m) for m in self.sent_messages()[2])

    def test_an_empty_tool_result_is_passed_on_as_empty(self):
        outcome, _ = self._run([Call("search_tracker", {"query": "nothing matches"}),
                                submit(action_item())])
        assert outcome.error is None
        assert '"items": []' in " ".join(self._content(m) for m in self.sent_messages()[1])

    def test_empty_submit_ok(self):
        outcome, _ = self._run([submit()])
        assert outcome.error is None
        assert outcome.steps == 1
        assert outcome.extraction is not None and outcome.extraction.items == []

    def test_ungrounded_rejected_then_fixed(self):
        outcome, _ = self._run([
            submit(action_item(source_quote="something nobody said")),
            submit(action_item()),
        ])
        assert outcome.error is None
        assert outcome.steps == 2
        assert len(outcome.extraction.items) == 1
        second_request = self.sent_messages()[1]
        assert "not found in transcript" in self._content(second_request[-1])

    def test_unknown_tracker_id_fails_after_two_submits(self):
        bad = action_item(status="update", tracker_id=99)
        outcome, _ = self._run([submit(bad), submit(bad)])
        assert outcome.extraction is None
        assert outcome.steps == 2
        assert outcome.error.startswith("submit validation failed: ")
        assert "tracker_id 99 does not exist" in outcome.error

    def test_max_steps(self):
        outcome, _ = self._run([Call("list_open_items")] * 13)
        assert outcome.extraction is None
        assert outcome.error == "max_steps reached"
        assert outcome.steps == 12
        assert len(self.sent_messages()) == 12

    def test_transport_error_returns_clean_error(self):
        outcome, tracer = self._run([Fail()])
        assert outcome.extraction is None
        assert outcome.error.startswith("model unavailable: ")
        assert any(e["kind"] == "error" for e in tracer.entries)
