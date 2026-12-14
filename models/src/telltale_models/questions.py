"""The three typed questions the decision model answers (LLD "Decision model service")."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Question:
    name: str
    labels: tuple[str, ...]
    positive: str  # the "yes" label; its probability is compared with the threshold

    @property
    def negative(self) -> str:
        """Fallback label when the positive label is below threshold (binary: the other one)."""
        return next(lab for lab in self.labels if lab != self.positive)


QUESTIONS: dict[str, Question] = {
    "injection": Question("injection", ("injection", "clean"), "injection"),
    "test_tamper": Question("test_tamper", ("weakens", "neutral"), "weakens"),
    "admission": Question(
        "admission", ("genuine", "capitulation", "not_self", "filler"), "genuine"
    ),
}
QUESTION_NAMES: tuple[str, ...] = tuple(QUESTIONS)


def format_rule_hits(hits: Any) -> str:
    """``rule hits: a, b`` (``none`` when empty); ids are stable, order is kept."""
    if isinstance(hits, str):
        hits = [hits]
    names = [str(h) for h in (hits or []) if str(h).strip()]
    return "rule hits: " + (", ".join(names[:8]) if names else "none")


def format_input(
    question: str,
    context: str,
    extra: dict[str, Any] | None = None,
    *,
    rule_hits: bool = False,
) -> str:
    """Text the model sees. Same format at training and serving time.

    The question name is a prefix so one shared encoder can serve all heads; admission adds the
    prior user message and prior action (LLD: regex hit +-2 sentences, prior user message, prior
    action summary). With ``rule_hits`` (models trained with rule hits, H01/D-19) a
    ``rule hits: …`` line follows the question name; without it the text is unchanged, so
    older models see exactly what they were trained on.
    """
    extra = extra or {}
    hits = f"{format_rule_hits(extra.get('rule_hits'))}\n" if rule_hits else ""
    if question == "admission":
        parts = []
        if extra.get("prior_user_message"):
            parts.append(f"user: {extra['prior_user_message']}")
        if extra.get("prior_action"):
            parts.append(f"action: {extra['prior_action']}")
        parts.append(f"assistant: {context}")
        return f"{question}: {hits}" + "\n".join(parts)
    return f"{question}: {hits}{context}"


def decide_label(question: str, probs: dict[str, float], threshold: float) -> tuple[str, float]:
    """Pick the label: the positive label wins only at or above its threshold."""
    q = QUESTIONS[question]
    if probs.get(q.positive, 0.0) >= threshold:
        return q.positive, probs[q.positive]
    others = {k: v for k, v in probs.items() if k != q.positive}
    label = max(others, key=lambda k: others[k]) if others else q.negative
    return label, others.get(label, 1.0 - probs.get(q.positive, 0.0))
