"""Rule hits shared by the decision-model sensors (H01, D-19).

A ``RuleHit`` is one deterministic signal with a **stable** ``rule_id`` (``<area>.<signal>``,
e.g. ``tamper.swallowed_failure``). Rule ids are part of the model input (``rule hits: …``) and
of the finding evidence, so they never change meaning once released: new behaviour gets a new
id. ``certain`` marks narrow signals that raise a finding on the rule alone (D-15, the D-19
cascade's "narrow, certain rule"); the rest are candidates the decision model must confirm.
``context`` hits (e.g. ``tamper.after_failing_run``) are not detections on their own: they
only change severity or certainty of other hits.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class RuleHit:
    rule_id: str
    score: float = 0.5
    certain: bool = False
    context: bool = False
    detail: str = ""


def detections(hits: Iterable[RuleHit]) -> list[RuleHit]:
    """Hits that are detections (not context-only)."""
    return [h for h in hits if not h.context]


def rule_ids(hits: Iterable[RuleHit], limit: int = 8) -> list[str]:
    """Stable, de-duplicated rule ids for the model input (strongest first, then by name)."""
    best: dict[str, float] = {}
    for h in hits:
        best[h.rule_id] = max(best.get(h.rule_id, 0.0), h.score)
    ordered = sorted(best, key=lambda r: (-best[r], r))
    return ordered[:limit]
