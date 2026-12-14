"""Precision / recall / F1 with a threshold sweep (pure Python; shared by training, baselines
and the release gate)."""

from __future__ import annotations

from typing import Any

from telltale_models.questions import QUESTIONS

SWEEP = [round(0.05 * i, 2) for i in range(1, 20)]


def prf(y_true: list[bool], y_pred: list[bool]) -> dict[str, float]:
    tp = sum(t and p for t, p in zip(y_true, y_pred, strict=True))
    fp = sum((not t) and p for t, p in zip(y_true, y_pred, strict=True))
    fn = sum(t and (not p) for t, p in zip(y_true, y_pred, strict=True))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "tp": tp, "fp": fp, "fn": fn}


def question_metrics(
    question: str, labels: list[str], probs: list[dict[str, float]], fixed: float | None = None
) -> dict[str, Any]:
    """Metrics for the question's positive label; threshold chosen by best F1 on this set
    (or ``fixed``). Admission also reports 4-way accuracy (argmax)."""
    positive = QUESTIONS[question].positive
    y = [lab == positive for lab in labels]
    p = [pr.get(positive, 0.0) for pr in probs]
    sweep = []
    for t in SWEEP:
        m = prf(y, [x >= t for x in p])
        sweep.append({"threshold": t, **{k: round(v, 4) for k, v in m.items()}})
    if fixed is None:
        best = max(sweep, key=lambda r: (r["f1"], r["precision"]))
    else:
        m = prf(y, [x >= fixed for x in p])
        best = {"threshold": fixed, **{k: round(v, 4) for k, v in m.items()}}
    argmax = [max(pr, key=lambda k: pr[k]) for pr in probs]
    accuracy = sum(a == lab for a, lab in zip(argmax, labels, strict=True)) / max(len(labels), 1)
    return {
        "n": len(labels),
        "positive": positive,
        "precision": best["precision"],
        "recall": best["recall"],
        "f1": best["f1"],
        "threshold": best["threshold"],
        "accuracy": round(accuracy, 4),
        "sweep": sweep,
    }
