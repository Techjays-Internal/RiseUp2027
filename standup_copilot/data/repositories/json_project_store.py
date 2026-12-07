"""ProjectStore in a local JSON file (data_store/projects.json): a list of assignments.

Written atomically (temp file + rename) so a crash never leaves half a file. A broken
file raises on load: silently starting empty would lose the user's confirmed choices.
"""
import json
import os
from pathlib import Path

from standup_copilot.domain.entities.project import ProjectAssignment
from standup_copilot.domain.repositories.project_store import ProjectStore


class JsonProjectStore(ProjectStore):
    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    def load(self) -> dict[str, ProjectAssignment]:
        if not self._path.exists():
            return {}
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            entries = [ProjectAssignment.model_validate(e) for e in raw]
        except (ValueError, TypeError) as e:
            raise ValueError(f"{self._path}: unreadable project list ({e})") from e
        return {a.series: a for a in entries}

    def save(self, assignments: dict[str, ProjectAssignment]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        rows = [a.model_dump() for _, a in sorted(assignments.items())]
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self._path)
