"""Eval cases stored as one directory each: transcript.txt, expected.json, [seed.json]."""
import json
from pathlib import Path

from pydantic import ValidationError

from standup_copilot.domain.entities.eval_case import EvalCase
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.eval_case_source import EvalCaseSource


class FileEvalCaseSource(EvalCaseSource):
    def __init__(self, root: Path) -> None:
        self._root = Path(root)

    def load(self, only: list[str] | None = None) -> list[EvalCase]:
        if not self._root.is_dir():
            raise ValueError(f"cases directory not found: {self._root}")
        dirs = sorted(
            d for d in self._root.iterdir() if d.is_dir() and not d.name.startswith(".")
        )
        if only is not None:
            unknown = sorted(set(only) - {d.name for d in dirs})
            if unknown:
                raise ValueError(f"unknown case id(s): {', '.join(unknown)}")
            dirs = [d for d in dirs if d.name in set(only)]
        return [self._load_case(d) for d in dirs]

    def _load_case(self, directory: Path) -> EvalCase:
        try:
            raw = json.loads((directory / "expected.json").read_text(encoding="utf-8"))
            transcript = (directory / "transcript.txt").read_text(encoding="utf-8")
            case = EvalCase.model_validate(
                {**raw, "transcript": transcript, "seed": self._load_seed(directory)}
            )
        except (OSError, ValueError, TypeError, ValidationError) as e:
            raise ValueError(f"case {directory.name}: {e}") from e
        if case.id != directory.name:
            raise ValueError(
                f"case {directory.name}: expected.json id '{case.id}' does not match directory"
            )
        return case

    @staticmethod
    def _load_seed(directory: Path) -> list[TrackerItem]:
        path = directory / "seed.json"
        if not path.exists():
            return []
        entries = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            raise ValueError("seed.json must be a JSON list of tracker items")
        return [TrackerItem.model_validate(e) for e in entries]
