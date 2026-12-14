"""Where project assignments live, and who suggests them."""
from abc import ABC, abstractmethod

from standup_copilot.domain.entities.project import ProjectAssignment, SeriesSample


class ProjectStore(ABC):
    @abstractmethod
    def load(self) -> dict[str, ProjectAssignment]:
        """Assignments by series; {} when nothing is saved yet."""

    @abstractmethod
    def save(self, assignments: dict[str, ProjectAssignment]) -> None:
        """Replace every saved assignment."""


class ProjectSuggester(ABC):
    @abstractmethod
    def suggest(self, samples: list[SeriesSample],
                known_projects: list[str]) -> list[ProjectAssignment]:
        """One unconfirmed assignment per sample it could place; reuses a known
        project name when a series belongs to it."""
