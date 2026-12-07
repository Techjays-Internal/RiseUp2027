"""Reads saved eval results: ``<dir>/*.json`` (extraction), ``holdout/``, ``research/``."""
import json
from datetime import datetime
from pathlib import Path

from standup_copilot.domain.entities.trust import EvalRun
from standup_copilot.domain.repositories.trust_sources import EvalHistoryReader

SUITES = {"": "extraction", "holdout": "holdout", "research": "research"}


class FileEvalHistory(EvalHistoryReader):
    def __init__(self, results_dir: Path) -> None:
        self._dir = Path(results_dir)

    def list_runs(self) -> list[EvalRun]:
        runs = []
        for sub, suite in SUITES.items():
            for path in sorted((self._dir / sub).glob("*.json")):
                try:
                    d = json.loads(path.read_text(encoding="utf-8"))
                    runs.append(EvalRun(suite, str(d["engine"]), str(d.get("model", "")),
                                        datetime.fromisoformat(d["started_at"]),
                                        int(d["passed"]), int(d["failed"]),
                                        int(d.get("errored", 0))))
                except (OSError, ValueError, KeyError, TypeError):
                    continue  # a broken results file must not hide the others
        return runs
