"""Evaluate rules, the interim injection classifier and a Telltale model on one split, in the
same metrics format (M05-T05 baselines; feeds the M14 comparison table).

    uv run python -m telltale_models.train.baselines --split dev [--interim DIR] [--model DIR]

Writes ``models/metrics/baselines-<split>.json``::

    {"split": "dev", "questions": {"injection": {"rules": {...}, "interim": {...},
                                                  "model": {...}}, ...}}

Rules and the interim classifier use a fixed threshold of 0.5 (they are not tuned); the model
uses the threshold chosen on dev (from its ``meta.json``/metrics) so held-out numbers are honest.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from telltale_models.backends import OnnxClassifier
from telltale_models.datasets.build import DEFAULT_OUT
from telltale_models.datasets.common import Example, read_jsonl
from telltale_models.questions import QUESTIONS
from telltale_models.rules import rule_decide
from telltale_models.train.metrics import question_metrics

METRICS_DIR = Path(__file__).resolve().parents[3] / "metrics"


def load(split: str, data_dir: Path = DEFAULT_OUT) -> dict[str, list[Example]]:
    return {q: read_jsonl(data_dir / q / f"{split}.jsonl") for q in QUESTIONS}


def _strip(m: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in m.items() if k != "sweep"}


def rules_metrics(q: str, exs: list[Example]) -> dict[str, Any]:
    probs = [rule_decide(q, ex.text, ex.extra).labels for ex in exs]
    return _strip(question_metrics(q, [ex.label for ex in exs], probs, fixed=0.5))


def onnx_metrics(
    clf: OnnxClassifier, q: str, exs: list[Example], threshold: float | None
) -> dict[str, Any]:
    t0 = time.perf_counter()
    probs = [p for p, _ in clf.predict(q, [(ex.text, ex.extra) for ex in exs])]
    ms = (time.perf_counter() - t0) * 1000 / max(len(exs), 1)
    m = _strip(question_metrics(q, [ex.label for ex in exs], probs, fixed=threshold))
    m["ms_per_item"] = round(ms, 2)
    return m


def run(
    split: str,
    interim: Path | None = None,
    model: Path | None = None,
    data_dir: Path = DEFAULT_OUT,
) -> dict[str, Any]:
    data = load(split, data_dir)
    out: dict[str, Any] = {"split": split, "questions": {q: {} for q in QUESTIONS}}
    for q, exs in data.items():
        out["questions"][q]["rules"] = rules_metrics(q, exs)
    if interim:
        clf = OnnxClassifier.load(interim)
        out["interim_version"] = clf.version
        out["questions"]["injection"]["interim"] = onnx_metrics(
            clf, "injection", data["injection"], 0.5
        )
    if model:
        clf = OnnxClassifier.load(model)
        out["model_version"] = clf.version
        thresholds = json.loads((model / "metrics.json").read_text())["questions"]
        for q, exs in data.items():
            if q in clf.heads:
                out["questions"][q]["model"] = onnx_metrics(clf, q, exs, thresholds[q]["threshold"])
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Baseline comparison on one split")
    ap.add_argument("--split", default="dev", choices=["dev", "heldout"])
    ap.add_argument("--interim", type=Path, default=None)
    ap.add_argument("--model", type=Path, default=None)
    ap.add_argument("--data", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    result = run(args.split, args.interim, args.model, args.data)
    out = args.out or METRICS_DIR / f"baselines-{args.split}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")
    for q, rows in result["questions"].items():
        for name, m in rows.items():
            print(f"{q:12s} {name:8s} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
