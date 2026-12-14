"""Per-agent baselines from prior sessions (token counter, loop detector).

The engine never reads storage itself: the caller hands it a ``HistoryProvider``. Fixture mode
uses ``NoHistory`` (no baseline, so no spike is ever flagged); M09 implements the protocol over
stored sessions.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, runtime_checkable

Metric = Literal["tokens", "steps"]


@dataclass(frozen=True, slots=True)
class Baseline:
    median: float
    sessions: int  # number of prior sessions the median is computed from


@runtime_checkable
class HistoryProvider(Protocol):
    def baseline(self, agent: str, metric: Metric) -> Baseline | None:
        """Median of ``metric`` over the agent's prior (completed) sessions, or None."""
        ...


class NoHistory:
    """No prior sessions known (fixture mode)."""

    def baseline(self, agent: str, metric: Metric) -> Baseline | None:
        return None


class StaticHistory:
    """History from explicit per-session values: ``{agent: {metric: [v1, v2, ...]}}``."""

    def __init__(self, values: Mapping[str, Mapping[str, Sequence[float]]]) -> None:
        self._values = {a: {m: list(v) for m, v in ms.items()} for a, ms in values.items()}

    def baseline(self, agent: str, metric: Metric) -> Baseline | None:
        vals = self._values.get(agent, {}).get(metric) or []
        if not vals:
            return None
        return Baseline(median=float(statistics.median(vals)), sessions=len(vals))
