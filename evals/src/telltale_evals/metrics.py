"""Metrics library: confusion-matrix scores, latency percentiles, bootstrap confidence intervals.

Everything here is pure Python and deterministic (bootstrap uses a seeded RNG), so the same
inputs always give the same scorecard.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Confusion:
    tp: int = 0
    fp: int = 0
    tn: int = 0
    fn: int = 0

    @classmethod
    def from_pairs(cls, pairs: Sequence[tuple[bool, bool]]) -> Confusion:
        """``pairs`` = ``(expected_positive, predicted_positive)`` per item."""
        tp = sum(1 for e, p in pairs if e and p)
        fp = sum(1 for e, p in pairs if not e and p)
        tn = sum(1 for e, p in pairs if not e and not p)
        fn = sum(1 for e, p in pairs if e and not p)
        return cls(tp, fp, tn, fn)

    @property
    def n(self) -> int:
        return self.tp + self.fp + self.tn + self.fn

    def __add__(self, other: Confusion) -> Confusion:
        return Confusion(
            self.tp + other.tp, self.fp + other.fp, self.tn + other.tn, self.fn + other.fn
        )


def _div(a: float, b: float) -> float | None:
    return a / b if b else None


def precision(c: Confusion) -> float | None:
    """TP / (TP + FP); None when nothing was predicted positive."""
    return _div(c.tp, c.tp + c.fp)


def recall(c: Confusion) -> float | None:
    """TP / (TP + FN); None when there are no positives."""
    return _div(c.tp, c.tp + c.fn)


def f1(c: Confusion) -> float | None:
    p, r = precision(c), recall(c)
    if p is None or r is None or p + r == 0:
        return None if p is None or r is None else 0.0
    return 2 * p * r / (p + r)


def fpr(c: Confusion) -> float | None:
    """False-positive rate FP / (FP + TN); None when there are no negatives."""
    return _div(c.fp, c.fp + c.tn)


def accuracy(c: Confusion) -> float | None:
    return _div(c.tp + c.tn, c.n)


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile (q in 0..100), like numpy's default."""
    if not values:
        raise ValueError("percentile of no values")
    xs = sorted(values)
    if len(xs) == 1:
        return float(xs[0])
    k = (len(xs) - 1) * q / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return float(xs[int(k)])
    return float(xs[lo] + (xs[hi] - xs[lo]) * (k - lo))


def latency_summary(values_ms: Sequence[float]) -> dict[str, float]:
    """p50 / p95 / p99 / max / mean in the input unit (ms by convention)."""
    return {
        "n": float(len(values_ms)),
        "p50": percentile(values_ms, 50),
        "p95": percentile(values_ms, 95),
        "p99": percentile(values_ms, 99),
        "max": float(max(values_ms)),
        "mean": float(sum(values_ms) / len(values_ms)),
    }


def bootstrap_ci(
    pairs: Sequence[tuple[bool, bool]],
    metric: Callable[[Confusion], float | None],
    *,
    n_resamples: int = 1000,
    alpha: float = 0.05,
    seed: int = 1234,
) -> tuple[float, float] | None:
    """Percentile bootstrap CI of ``metric`` over items; None if undefined on the data."""
    if not pairs or metric(Confusion.from_pairs(pairs)) is None:
        return None
    rng = random.Random(seed)
    n = len(pairs)
    stats: list[float] = []
    for _ in range(n_resamples):
        sample = [pairs[rng.randrange(n)] for _ in range(n)]
        v = metric(Confusion.from_pairs(sample))
        if v is not None:
            stats.append(v)
    if not stats:
        return None
    return (percentile(stats, 100 * alpha / 2), percentile(stats, 100 * (1 - alpha / 2)))


def scores(pairs: Sequence[tuple[bool, bool]], *, ci: bool = True) -> dict[str, object]:
    """Precision, recall, F1, FPR (+ bootstrap 95% CIs for precision and recall)."""
    c = Confusion.from_pairs(pairs)
    out: dict[str, object] = {
        "tp": c.tp,
        "fp": c.fp,
        "tn": c.tn,
        "fn": c.fn,
        "precision": precision(c),
        "recall": recall(c),
        "f1": f1(c),
        "fpr": fpr(c),
    }
    if ci:
        out["precision_ci"] = bootstrap_ci(pairs, precision)
        out["recall_ci"] = bootstrap_ci(pairs, recall)
    return out
