"""Group readings into findings and rank them.

Readings with the same sensor, endpoint, label and evidence hash in one session become one
finding with an occurrence count. Ranking: severity, then confidence, then recency (all
descending). Severity is compared first, so a high finding always ranks above a medium one.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any

from telltale_core.models import SEVERITY_RANK, Finding, Reading, Severity
from telltale_core.patterns import PLACEHOLDER_RE
from telltale_sensors.spans import short_hash
from telltale_sensors.text import TextInputs, render


def evidence_hash(reading: Reading) -> str:
    """What makes two readings 'the same': the secret hash, else the evidence excerpt."""
    ev = reading.evidence
    if ev is None or not ev.excerpt:
        return "-"
    if reading.label.startswith("secret."):
        matches = list(PLACEHOLDER_RE.finditer(ev.excerpt))
        if matches:  # the secret's own placeholder ends the excerpt
            return matches[-1].group("hash8")
    return short_hash(" ".join(ev.excerpt.split()), n=8)


def group_key(reading: Reading, endpoint_key: str) -> str:
    return "|".join((reading.sensor or "?", endpoint_key, reading.label, evidence_hash(reading)))


@dataclass
class GroupedFinding:
    """A finding plus engine-side facts not in the core model (endpoint name, value, tool)."""

    finding: Finding
    endpoint_name: str
    value: float | None = None
    tool: str | None = None
    text_inputs: TextInputs | None = None

    def view(self) -> dict[str, Any]:
        """Finding as plain data plus ``endpoint_name`` and ``value`` (for --compare / output)."""
        data = self.finding.model_dump(mode="json", exclude_none=True)
        data["endpoint_name"] = self.endpoint_name
        if self.value is not None:
            data["value"] = self.value
        if self.tool is not None:
            data["tool"] = self.tool
        return data


def rank_key(g: GroupedFinding | Finding) -> tuple[int, float, float]:
    f = g.finding if isinstance(g, GroupedFinding) else g
    at = f.updated_at or f.created_at
    return (SEVERITY_RANK[Severity(f.severity)], f.confidence, at.timestamp() if at else 0.0)


def rank(findings: Iterable[GroupedFinding]) -> list[GroupedFinding]:
    return sorted(findings, key=rank_key, reverse=True)


class Grouper:
    """In-memory grouping state: (session_id, group_key) → GroupedFinding."""

    def __init__(self) -> None:
        self._groups: dict[tuple[str, str], GroupedFinding] = {}

    def add(
        self,
        reading: Reading,
        *,
        endpoint_name: str,
        text_inputs: TextInputs,
        tool: str | None,
        at: datetime | None,
    ) -> GroupedFinding:
        session_id = reading.session_id or "unknown"
        endpoint_key = reading.endpoint_id or endpoint_name
        key = group_key(reading, endpoint_key)
        existing = self._groups.get((session_id, key))
        if existing is None:
            finding = Finding(
                finding_id=f"fd_{short_hash(session_id, key)}",
                sensor=reading.sensor or "?",
                label=reading.label,
                group_key=key,
                session_id=session_id,
                endpoint_id=reading.endpoint_id,
                severity=reading.severity,
                confidence=reading.confidence,
                occurrences=1,
                first_reading=reading.reading_id,
                last_reading=reading.reading_id,
                text=render(text_inputs),
                step=text_inputs.step,
                linked_span_id=reading.linked_span_id,
                created_at=at,
                updated_at=at,
            )
            grouped = GroupedFinding(finding, endpoint_name, reading.value, tool, text_inputs)
            self._groups[(session_id, key)] = grouped
            return grouped
        f = existing.finding
        f.occurrences += 1
        f.last_reading = reading.reading_id
        f.updated_at = at or f.updated_at
        if SEVERITY_RANK[Severity(reading.severity)] > SEVERITY_RANK[Severity(f.severity)]:
            f.severity = reading.severity
        f.confidence = max(f.confidence, reading.confidence)
        if f.linked_span_id is None and reading.linked_span_id:
            f.linked_span_id = reading.linked_span_id
        if reading.value is not None and (existing.value is None or reading.value > existing.value):
            existing.value = reading.value
            if existing.text_inputs is not None:
                existing.text_inputs = replace(existing.text_inputs, value=reading.value)
                f.text = render(existing.text_inputs)
        return existing

    def findings(self, session_id: str | None = None) -> list[GroupedFinding]:
        items = [g for (sid, _), g in self._groups.items() if session_id in (None, sid)]
        return rank(items)
