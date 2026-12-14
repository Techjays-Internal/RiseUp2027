"""Answers a question about past meetings with a cited research report."""
from dataclasses import dataclass, field

from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.repositories.research_engine import (
    ResearchEngine,
    ResearchRequest,
)
from standup_copilot.domain.repositories.tracer import Tracer
from standup_copilot.domain.usecases.report_validator import ReportValidator
from standup_copilot.domain.usecases.toolbox import Toolbox


@dataclass
class ResearchResult:
    report: ResearchReport | None
    steps: int = 0
    trace_location: str = ""
    error: str | None = None
    trace_summary: dict = field(default_factory=dict)


class ResearchQuestion:
    def __init__(self, engine: ResearchEngine, toolbox: Toolbox,
                 validator: ReportValidator, tracer: Tracer) -> None:
        self._engine = engine
        self._toolbox = toolbox
        self._validator = validator
        self._tracer = tracer

    def execute(self, request: ResearchRequest) -> ResearchResult:
        if not request.question.strip():
            return ResearchResult(None, error="question is empty")
        outcome = self._engine.run(request, self._toolbox, self._validator, self._tracer)
        error = outcome.error
        if error is None and outcome.report is None:
            error = "engine returned no report"
        result = ResearchResult(outcome.report, outcome.steps, self._tracer.location, error)
        if error is not None:  # the run's final outcome belongs in its trace
            self._tracer.log("error", "run", None, None, error=error)
        try:
            result.trace_summary = self._tracer.summary()
        except Exception:  # noqa: BLE001 -- a summary is optional
            result.trace_summary = {}
        return result
