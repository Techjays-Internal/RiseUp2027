"""Where eval cases come from."""
from abc import ABC, abstractmethod

from standup_copilot.domain.entities.eval_case import EvalCase


class EvalCaseSource(ABC):
    @abstractmethod
    def load(self, only: list[str] | None = None) -> list[EvalCase]:
        """Cases sorted by id; ``only`` restricts to those ids.

        Raises ValueError for an unreadable or invalid case, or an unknown id.
        """
