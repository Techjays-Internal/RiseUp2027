"""Runs an agent engine on a transcript and applies the validated result."""
from dataclasses import dataclass, field

from standup_copilot.domain.entities.extraction import ExtractedItem, Extraction
from standup_copilot.domain.repositories.agent_engine import (
    AgentEngine,
    AgentOutcome,
    AgentRequest,
)
from standup_copilot.domain.repositories.tracer import Tracer
from standup_copilot.domain.repositories.tracker_repository import (
    TrackerReader,
    TrackerWriter,
)
from standup_copilot.domain.rules.reconcile import (
    mark_resolved,
    propose_close,
    merge_update,
    new_tracker_item,
)
from standup_copilot.domain.usecases.submission_validator import SubmissionValidator
from standup_copilot.domain.usecases.toolbox import Toolbox


def _empty_writes() -> dict[str, list[int]]:
    return {"inserted": [], "updated": [], "resolved": [], "proposed": []}


@dataclass
class RunResult:
    extraction: Extraction | None
    writes: dict[str, list[int]] = field(default_factory=_empty_writes)
    steps: int = 0
    trace_location: str = ""
    error: str | None = None
    trace_summary: dict = field(default_factory=dict)


class ProcessTranscript:
    def __init__(
        self,
        engine: AgentEngine,
        toolbox: Toolbox,
        validator: SubmissionValidator,
        writer: TrackerWriter,
        reader: TrackerReader,
        tracer: Tracer,
        confirm_closes: bool = False,
    ) -> None:
        """``confirm_closes``: the agent may not close an item by itself; it proposes
        the close and the owner confirms (the write guard used by real ingests)."""
        self._confirm_closes = confirm_closes
        self._engine = engine
        self._toolbox = toolbox
        self._validator = validator
        self._writer = writer
        self._reader = reader
        self._tracer = tracer

    @property
    def trace_location(self) -> str:
        return self._tracer.location

    def execute(self, request: AgentRequest) -> RunResult:
        outcome = self._engine.run(request, self._toolbox, self._validator, self._tracer)
        result = self._run(outcome, request)
        if result.error is not None:  # the run's final outcome belongs in its trace
            self._tracer.log("error", "run", None, None, error=result.error)
        try:
            result.trace_summary = self._tracer.summary()
        except Exception:  # noqa: BLE001 -- a summary is optional; the writes already happened
            result.trace_summary = {}
        return result

    def _run(self, outcome: AgentOutcome, request: AgentRequest) -> RunResult:
        result = RunResult(
            extraction=outcome.extraction,
            steps=outcome.steps,
            trace_location=self._tracer.location,
            error=outcome.error,
        )
        if result.error is not None:
            return result
        if outcome.extraction is None:
            result.error = "engine returned no extraction"
            return result
        for item in outcome.extraction.items:
            try:
                self._apply(item, request, result.writes)
            except Exception as e:  # report, never raise: earlier writes stay listed
                result.error = f"tracker write failed: {type(e).__name__}: {e}"
                break
        return result

    def _apply(
        self, item: ExtractedItem, request: AgentRequest, writes: dict[str, list[int]]
    ) -> None:
        if item.status == "new":
            writes["inserted"].append(
                self._writer.add(new_tracker_item(item, request.meeting_date))
            )
            return
        existing = self._reader.get(item.tracker_id)
        if existing is None:
            raise KeyError(f"tracker_id {item.tracker_id} does not exist")
        if item.status == "update":
            self._writer.save(merge_update(existing, item, request.meeting_date))
            writes["updated"].append(item.tracker_id)
        elif self._confirm_closes:
            self._writer.save(propose_close(existing, request.meeting_date, item.source_quote))
            writes["proposed"].append(item.tracker_id)
        else:
            self._writer.save(mark_resolved(existing, request.meeting_date, item.source_quote))
            writes["resolved"].append(item.tracker_id)
