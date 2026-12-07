"""Research engine abstraction: answers a question by investigating the archive."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING

from standup_copilot.domain.entities.research import ResearchReport
from standup_copilot.domain.repositories.tracer import Tracer

if TYPE_CHECKING:
    from standup_copilot.domain.usecases.report_validator import ReportValidator
    from standup_copilot.domain.usecases.toolbox import Toolbox


@dataclass(frozen=True)
class ResearchRequest:
    question: str
    today: date
    max_steps: int = 20


@dataclass
class ResearchOutcome:
    report: ResearchReport | None
    steps: int
    error: str | None


class ResearchEngine(ABC):
    @abstractmethod
    def run(
        self,
        request: ResearchRequest,
        toolbox: "Toolbox",
        validator: "ReportValidator",
        tracer: Tracer,
    ) -> ResearchOutcome:
        """Investigate and report. Must never raise for model or transport failures;
        return an outcome with ``error`` set instead (same prefixes as AgentEngine)."""
