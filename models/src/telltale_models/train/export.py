"""Merge the LoRA adapter, export all heads to one ONNX file, validate against PyTorch (M05-T04).

    uv run --extra train python -m telltale_models.train.export models/artifacts/tt-mbert-0.1

Writes ``model.onnx`` and ``meta.json`` (see ``telltale_models.backends``) into the run dir.
Validation runs ``--validate`` dev samples through both runtimes and records the largest
probability difference (must be < 0.01).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import torch

from telltale_models.backends import OnnxClassifier
from telltale_models.datasets.common import Example, read_jsonl
from telltale_models.questions import QUESTIONS
from telltale_models.train.config import TrainConfig
from telltale_models.train.model import ExportModule, load_trained
from telltale_models.train.trainer import predict

TOLERANCE = 0.01


def export_onnx(model: Any, path: Path, opset: int = 17) -> None:
    wrapper = ExportModule(model).eval()
    ids = torch.tensor([[1, 2, 3, 4, 5, 6, 7, 8], [1, 2, 3, 4, 5, 0, 0, 0]], dtype=torch.long)
    mask = (ids != 0).long()
    names = list(QUESTIONS)
    with torch.no_grad():
        torch.onnx.export(
            wrapper,
            (ids, mask),
            str(path),
            input_names=["input_ids", "attention_mask"],
            output_names=names,
            dynamic_axes={
                "input_ids": {0: "batch", 1: "seq"},
                "attention_mask": {0: "batch", 1: "seq"},
                **{n: {0: "batch"} for n in names},
            },
            opset_version=opset,
            dynamo=False,
        )


def write_meta(run_dir: Path, cfg: TrainConfig, serve: list[str], extra: dict[str, Any]) -> None:
    meta = {
        "name": Path(cfg.base_model).name,
        "base_model": cfg.base_model,
        "version": cfg.version,
        "adapter": f"{cfg.version}-lora",
        "onnx": "model.onnx",
        "tokenizer": "tokenizer.json",
        "max_length": cfg.export.max_length,
        "use_prefix": True,
        "inputs": {"rule_hits": bool(getattr(cfg, "rule_hits_input", False))},
        "heads": {q: {"output": q, "labels": list(s.labels)} for q, s in QUESTIONS.items()},
        "serve": serve,
        **extra,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")


def validation_samples(cfg: TrainConfig, n: int) -> list[Example]:
    out: list[Example] = []
    per_q = -(-n // len(cfg.data.dev))
    for _q, p in sorted(cfg.data.dev.items()):
        out += read_jsonl(cfg.path(p))[:per_q]
    return out[:n]


def validate(run_dir: Path, model: Any, samples: list[Example]) -> float:
    """Largest |p_onnx - p_torch| over samples (same tokenisation, same chunk)."""
    clf = OnnxClassifier.load(run_dir)  # same encoder (2,048-token chunks) for both runtimes
    worst = 0.0
    for q in QUESTIONS:
        exs = [ex for ex in samples if ex.question == q]
        if not exs:
            continue
        torch_p = predict(model, clf.encoder, q, exs, torch.device("cpu"))  # same rule-hit input
        onnx_p = clf.predict(q, [(ex.text, ex.extra) for ex in exs])
        for tp, (op, _n) in zip(torch_p, onnx_p, strict=True):
            worst = max(worst, max(abs(tp[k] - op[k]) for k in tp))
    return worst


def serve_list(run_dir: Path, metrics_dir: Path | None = None) -> list[str]:
    """Heads to serve: those whose dev F1 is at least the best baseline's dev F1."""
    metrics = json.loads((run_dir / "metrics.json").read_text())["questions"]
    base_file = (metrics_dir or run_dir) / "baselines-dev.json"
    if not base_file.is_file():
        return list(metrics)
    baselines = json.loads(base_file.read_text())["questions"]
    serve = []
    for q, m in metrics.items():
        # The model's own row (a previous version, maybe on another dev set) is not a baseline.
        rows = {k: b for k, b in baselines.get(q, {}).items() if k != "model"}
        best = max((b["f1"] for b in rows.values()), default=0.0)
        if m["f1"] >= best:
            serve.append(q)
    return serve


def export(run_dir: Path, n_validate: int = 50, metrics_dir: Path | None = None) -> dict[str, Any]:
    cfg = TrainConfig.model_validate_json((run_dir / "train_config.json").read_text())
    model = load_trained(cfg.path(cfg.base_model), run_dir, attn="eager")
    onnx_path = run_dir / "model.onnx"
    export_onnx(model, onnx_path, cfg.export.opset)
    serve = serve_list(run_dir, metrics_dir)
    write_meta(run_dir, cfg, serve, {})
    samples = validation_samples(cfg, n_validate)
    diff = validate(run_dir, model, samples)
    report = {"max_abs_diff": round(diff, 6), "samples": len(samples), "tolerance": TOLERANCE}
    write_meta(run_dir, cfg, serve, {"onnx_validation": report})
    if diff >= TOLERANCE:
        raise RuntimeError(f"ONNX and PyTorch differ by {diff:.4f} (>= {TOLERANCE})")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Merge adapter and export to ONNX")
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--validate", type=int, default=50)
    ap.add_argument("--metrics-dir", type=Path, default=None)
    args = ap.parse_args(argv)
    report = export(args.run_dir, args.validate, args.metrics_dir)
    print(json.dumps(report))
    print(f"serve: {json.loads((args.run_dir / 'meta.json').read_text())['serve']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
