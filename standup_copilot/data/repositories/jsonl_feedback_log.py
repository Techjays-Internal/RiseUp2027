"""FeedbackLog as an append-only JSON-lines file (data_store/feedback.jsonl)."""
import json
from datetime import datetime
from pathlib import Path

from standup_copilot.domain.entities.feedback import FeedbackEvent
from standup_copilot.domain.repositories.feedback_log import FeedbackLog


class JsonlFeedbackLog(FeedbackLog):
    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    def record(self, event: FeedbackEvent) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        row = {**event.__dict__, "at": event.at.isoformat()}
        with self._path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def events(self) -> list[FeedbackEvent]:
        if not self._path.exists():
            return []
        out = []
        for line in self._path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
                row["at"] = datetime.fromisoformat(row["at"])
                out.append(FeedbackEvent(**row))
            except (ValueError, TypeError, KeyError):
                continue  # a torn last line (crash mid-write) is skipped, not fatal
        return out
