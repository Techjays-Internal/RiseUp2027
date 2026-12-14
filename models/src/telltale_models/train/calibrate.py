"""Temperature scaling per question (H01-T03, D-19).

The decision model's softmax is divided by a temperature ``T`` per question
(``p = softmax(z / T)``), fitted on dev data by minimising the negative log-likelihood over a
log-spaced grid (no optimiser dependency; the grid is fine enough for one scalar). ``T > 1``
softens an over-confident head. Temperatures are stored in the model's ``meta.json``
(``"temperature": {"injection": 1.8, ...}``) and applied by ``OnnxClassifier`` at serving time,
so they travel with the model version.

Probabilities stand in for logits: ``softmax(log p / T) == softmax(z / T)`` because a softmax is
shift-invariant, so a served model can be calibrated from its own outputs.

    uv run python -m telltale_models.train.calibrate <model_dir> --items dev.jsonl [--write]
"""

from __future__ import annotations

import argparse
import json
import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from telltale_models.questions import QUESTIONS

GRID = [round(math.exp(math.log(0.25) + i * (math.log(10.0) - math.log(0.25)) / 120), 4)
        for i in range(121)]  # fmt: skip
EPS = 1e-6


def scale(probs: dict[str, float], t: float) -> dict[str, float]:
    """Apply temperature ``t`` to a probability vector."""
    if t == 1.0:
        return dict(probs)
    logs = {k: math.log(max(v, EPS)) / t for k, v in probs.items()}
    top = max(logs.values())
    exps = {k: math.exp(v - top) for k, v in logs.items()}
    total = sum(exps.values())
    return {k: v / total for k, v in exps.items()}


def nll(question: str, probs: Sequence[dict[str, float]], labels: Sequence[str], t: float) -> float:
    total = 0.0
    for p, lab in zip(probs, labels, strict=True):
        q = scale(p, t)
        total -= math.log(max(q.get(lab, 0.0), EPS))
    return total / max(len(labels), 1)


def fit_temperature(
    question: str, probs: Sequence[dict[str, float]], labels: Sequence[str]
) -> float:
    """Temperature minimising dev NLL (1.0 when there is nothing to fit)."""
    if not probs:
        return 1.0
    best = min(GRID, key=lambda t: (nll(question, probs, labels, t), abs(math.log(t))))
    return float(best)


def ece(y: Sequence[bool], p: Sequence[float], bins: int = 10) -> float:
    """Expected calibration error of the positive-class probability (equal-width bins)."""
    n = len(y)
    if n == 0:
        return 0.0
    total = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, x in enumerate(p) if (lo <= x < hi) or (b == bins - 1 and x == 1.0)]
        if not idx:
            continue
        conf = sum(p[i] for i in idx) / len(idx)
        acc = sum(1 for i in idx if y[i]) / len(idx)
        total += len(idx) / n * abs(conf - acc)
    return total


def calibrate(items: Sequence[dict[str, Any]], predict: Any) -> dict[str, dict[str, float]]:
    """Fit one temperature per question.

    ``items``: ``{question, context, extra, label}`` with ``label`` a label name or a bool
    (True = the positive label); ``predict(question, [(context, extra)]) -> [(probs, n)]``.
    Returns ``{question: {temperature, ece_before, ece_after, nll_before, nll_after, n}}``.
    """
    out: dict[str, dict[str, float]] = {}
    for q, spec in QUESTIONS.items():
        its = [it for it in items if it["question"] == q]
        if not its:
            continue
        results = predict(q, [(it["context"], it.get("extra")) for it in its])
        probs = [r[0] for r in results]
        labels = [_label(q, it["label"]) for it in its]
        t = fit_temperature(q, probs, labels)
        y = [lab == spec.positive for lab in labels]
        before = [p.get(spec.positive, 0.0) for p in probs]
        after = [scale(p, t).get(spec.positive, 0.0) for p in probs]
        out[q] = {
            "temperature": t,
            "n": float(len(its)),
            "ece_before": round(ece(y, before), 4),
            "ece_after": round(ece(y, after), 4),
            "nll_before": round(nll(q, probs, labels, 1.0), 4),
            "nll_after": round(nll(q, probs, labels, t), 4),
        }
    return out


def _label(question: str, label: Any) -> str:
    spec = QUESTIONS[question]
    if isinstance(label, bool):
        return spec.positive if label else spec.negative
    return str(label)


def write_temperatures(model_dir: Path, report: dict[str, dict[str, float]]) -> None:
    """Store temperatures (and the fit report) in ``meta.json`` of an exported model."""
    meta_path = model_dir / "meta.json"
    meta = json.loads(meta_path.read_text())
    meta["temperature"] = {q: r["temperature"] for q, r in report.items()}
    meta["calibration"] = report
    meta_path.write_text(json.dumps(meta, indent=2) + "\n")


def main(argv: list[str] | None = None) -> int:
    from telltale_models.backends import OnnxClassifier  # noqa: PLC0415

    ap = argparse.ArgumentParser(description="Fit per-question temperatures on dev items")
    ap.add_argument("model_dir", type=Path)
    ap.add_argument(
        "--items", type=Path, required=True, help="JSONL {question,context,extra,label}"
    )
    ap.add_argument("--write", action="store_true", help="store temperatures in meta.json")
    args = ap.parse_args(argv)
    items = [json.loads(line) for line in args.items.read_text().splitlines() if line.strip()]
    clf = OnnxClassifier.load(args.model_dir, calibrated=False)
    report = calibrate(items, clf.predict)
    print(json.dumps(report, indent=2))
    if args.write:
        write_temperatures(args.model_dir, report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
