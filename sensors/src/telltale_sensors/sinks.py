"""Where the engine writes readings and findings. In-memory here; M09 adds a storage sink."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from telltale_core.models import Finding, Reading
from telltale_sensors.grouping import GroupedFinding, rank


@runtime_checkable
class FindingSink(Protocol):
    def write_readings(self, readings: Sequence[Reading]) -> None:
        """Persist the readings for one span (all severities, including info)."""
        ...

    def upsert_finding(self, grouped: GroupedFinding) -> None:
        """Insert or update a finding, keyed by ``(session_id, group_key)``."""
        ...


class InMemoryFindingSink:
    def __init__(self) -> None:
        self.readings: list[Reading] = []
        self._findings: dict[tuple[str, str], GroupedFinding] = {}

    def write_readings(self, readings: Sequence[Reading]) -> None:
        self.readings.extend(readings)

    def upsert_finding(self, grouped: GroupedFinding) -> None:
        f = grouped.finding
        self._findings[(f.session_id, f.group_key)] = grouped

    def grouped(self, session_id: str | None = None) -> list[GroupedFinding]:
        return rank(g for (sid, _), g in self._findings.items() if session_id in (None, sid))

    def findings(self, session_id: str | None = None) -> list[Finding]:
        return [g.finding for g in self.grouped(session_id)]
