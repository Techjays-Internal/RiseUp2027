"""TraceReader over the JSONL traces the tracer writes."""
import json
from pathlib import Path

from standup_copilot.domain.repositories.trace_reader import TraceReader, TraceStep


class JsonlTraceReader(TraceReader):
    def steps(self, location: str) -> list[TraceStep]:
        try:
            lines = Path(location).read_text(encoding="utf-8").splitlines()
        except (OSError, TypeError):
            return []
        out = []
        for line in lines:
            try:
                e = json.loads(line)
            except ValueError:
                continue  # a torn last line
            if isinstance(e, dict):
                out.append(TraceStep(str(e.get("kind")), str(e.get("name")), e.get("input"),
                                     e.get("output"), e.get("error")))
        return out
