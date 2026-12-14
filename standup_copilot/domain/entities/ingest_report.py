"""Outcome report of an ingest run."""
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

IngestOutcome = Literal["processed", "failed", "pending", "skipped", "would_process"]


@dataclass
class IngestLine:
    source_id: str
    meeting_slug: str
    meeting_title: str
    meeting_date: date | None
    outcome: IngestOutcome
    writes: dict
    error: str | None
    trace_location: str | None


@dataclass
class IngestReport:
    lines: list[IngestLine] = field(default_factory=list)
    filtered: int = 0

    def _count(self, outcome: IngestOutcome) -> int:
        return sum(1 for line in self.lines if line.outcome == outcome)

    @property
    def processed(self) -> int:
        return self._count("processed")

    @property
    def failed(self) -> int:
        return self._count("failed")

    @property
    def pending(self) -> int:
        return self._count("pending")

    @property
    def skipped(self) -> int:
        return self._count("skipped")
