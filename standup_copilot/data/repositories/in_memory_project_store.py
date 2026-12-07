"""In-memory ProjectStore (tests)."""
from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.domain.repositories.project_store import ProjectStore


class InMemoryProjectStore(ProjectStore):
    def __init__(self, assignments: dict[str, ProjectAssignment] | None = None) -> None:
        self._assignments = dict(assignments or {})

    def load(self) -> dict[str, ProjectAssignment]:
        return dict(self._assignments)

    def save(self, assignments: dict[str, ProjectAssignment]) -> None:
        self._assignments = dict(assignments)
