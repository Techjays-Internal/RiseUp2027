"""Read-only sources for the Trust page."""
from abc import ABC, abstractmethod

from standup_copilot.domain.entities.trust import AgentRun, EvalRun


class EvalHistoryReader(ABC):
    @abstractmethod
    def list_runs(self) -> list[EvalRun]:
        """Every saved eval run; unreadable files are skipped, never raised."""


class RunLogReader(ABC):
    @abstractmethod
    def list_runs(self) -> list[AgentRun]:
        """Every traced agent run; unreadable traces are skipped, never raised."""
