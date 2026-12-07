"""Runs research eval cases against a corpus archive and grades each report."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from standup_copilot.domain.entities.research_case import ResearchCase, ResearchCaseResult
from standup_copilot.domain.repositories.research_engine import ResearchRequest
from standup_copilot.domain.usecases.grade_research import GradeResearch
from standup_copilot.domain.usecases.research_question import ResearchQuestion

# Builds a research use case (fresh tracer) over the already-loaded corpus.
ResearchFactory = Callable[[ResearchCase], ResearchQuestion]
ProgressCallback = Callable[[int, int, str], None]


@dataclass
class ResearchSuiteResult:
    results: list[ResearchCaseResult]
    model: str

    def count(self, verdict: str) -> int:
        return sum(r.verdict == verdict for r in self.results)

    @property
    def pass_rate(self) -> float:
        return self.count("pass") / len(self.results) if self.results else 0.0

    @property
    def mean_score(self) -> float:
        return sum(r.score for r in self.results) / len(self.results) if self.results else 0.0


class RunResearchEvals:
    def __init__(self, make_run: ResearchFactory, grader: GradeResearch,
                 today: date, max_steps: int = 20) -> None:
        self._make_run = make_run
        self._grader = grader
        self._today = today
        self._max_steps = max_steps

    def execute(self, cases: list[ResearchCase], model: str,
                on_case_start: ProgressCallback | None = None) -> ResearchSuiteResult:
        results = []
        for index, case in enumerate(cases, start=1):
            if on_case_start is not None:
                on_case_start(index, len(cases), case.id)
            results.append(self._run_case(case))
        return ResearchSuiteResult(results, model)

    def _run_case(self, case: ResearchCase) -> ResearchCaseResult:
        try:
            run = self._make_run(case).execute(
                ResearchRequest(case.question, self._today, self._max_steps))
            return self._grader.grade(case, run)
        except Exception as e:  # one bad case must not stop the suite
            return ResearchCaseResult(case.id, "error", reasons=[f"{type(e).__name__}: {e}"],
                                      tags=list(case.tags))
