"""Run every eval case through the agent and grade it."""
from collections.abc import Callable
from dataclasses import dataclass

from dataclasses import asdict

from standup_copilot.domain.repositories.trace_reader import TraceReader
from standup_copilot.domain.rules.trajectory import check_extraction
from standup_copilot.domain.entities.eval_case import CaseResult, EvalCase
from standup_copilot.domain.repositories.agent_engine import AgentRequest
from standup_copilot.domain.repositories.eval_case_source import EvalCaseSource
from standup_copilot.domain.repositories.tracker_repository import TrackerReader
from standup_copilot.domain.usecases.grade_extraction import GradeExtraction
from standup_copilot.domain.usecases.process_transcript import ProcessTranscript

# Builds a fresh, seeded tracker and the use case wired to it, once per case.
RunFactory = Callable[[EvalCase], tuple[ProcessTranscript, TrackerReader]]
# Called as (index starting at 1, total, case id) before each case runs.
ProgressCallback = Callable[[int, int, str], None]


@dataclass
class SuiteResult:
    results: list[CaseResult]
    engine: str
    model: str

    def _count(self, verdict: str) -> int:
        return sum(r.verdict == verdict for r in self.results)

    @property
    def passed(self) -> int:
        return self._count("pass")

    @property
    def failed(self) -> int:
        return self._count("fail")

    @property
    def errored(self) -> int:
        return self._count("error")

    @property
    def pass_rate(self) -> float:
        return self.passed / len(self.results) if self.results else 0.0


class RunEvalSuite:
    def __init__(
        self, source: EvalCaseSource, make_run: RunFactory, grader: GradeExtraction,
        traces: TraceReader | None = None,
    ) -> None:
        self._source = source
        self._make_run = make_run
        self._grader = grader
        self._traces = traces

    def execute(
        self,
        engine: str,
        model: str,
        only: list[str] | None = None,
        on_case_start: ProgressCallback | None = None,
    ) -> SuiteResult:
        cases = self._source.load(only)
        results: list[CaseResult] = []
        for index, case in enumerate(cases, start=1):
            if on_case_start is not None:
                on_case_start(index, len(cases), case.id)
            results.append(self._run_case(case))
        return SuiteResult(results, engine, model)

    def _run_case(self, case: EvalCase) -> CaseResult:
        trace_location: str | None = None
        try:
            use_case, reader = self._make_run(case)
            trace_location = use_case.trace_location
            run = use_case.execute(AgentRequest(case.transcript, case.meeting_date))
            result = self._grader.grade(case, run, reader.all())
        except Exception as e:  # one bad case must not stop the suite
            result = CaseResult(
                case_id=case.id, verdict="error", reasons=[f"{type(e).__name__}: {e}"],
                trace_location=trace_location,
            )
        result.category = case.category
        if self._traces is not None and result.trace_location and result.verdict != "error":
            t = check_extraction(self._traces.steps(result.trace_location), bool(case.seed))
            result.trajectory = asdict(t) | {"ok": t.ok}
        return result
