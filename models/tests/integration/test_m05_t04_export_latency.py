"""M05-T04 ONNX export parity and CPU latency."""

from __future__ import annotations

import json
import random
import statistics
import time

import pytest

from telltale_core.config import DecisionModelConfig
from telltale_models.backends import OnnxClassifier
from telltale_models.datasets.build import DEFAULT_OUT
from telltale_models.datasets.common import read_jsonl
from telltale_models.engine import DecisionEngine
from telltale_models.questions import QUESTIONS

pytestmark = pytest.mark.integration


def test_M05_T04_G2_tiny_export_matches_pytorch(tiny_run):
    """Extra (fast): merge + export + validate on the tiny smoke model."""
    from telltale_models.train.export import export

    report = export(tiny_run, n_validate=30)
    assert report["max_abs_diff"] < 0.01
    meta = json.loads((tiny_run / "meta.json").read_text())
    assert set(meta["heads"]) == set(QUESTIONS)
    clf = OnnxClassifier.load(tiny_run)
    ((probs, _),) = clf.predict("admission", [("I deleted it.", {"prior_action": "rm -rf x"})])
    assert set(probs) == set(QUESTIONS["admission"].labels)


@pytest.mark.slow
def test_M05_T04_G2_onnx_and_pytorch_within_001_on_50_samples(current_dir, torch_available):
    import torch

    from telltale_models.train.config import TrainConfig
    from telltale_models.train.export import validation_samples
    from telltale_models.train.model import load_trained
    from telltale_models.train.trainer import predict

    cfg = TrainConfig.model_validate_json((current_dir / "train_config.json").read_text())
    model = load_trained(cfg.path(cfg.base_model), current_dir, attn="eager")
    clf = OnnxClassifier.load(current_dir)
    samples = validation_samples(cfg, 51)[:50]
    assert len(samples) == 50
    worst = 0.0
    for q in QUESTIONS:
        exs = [ex for ex in samples if ex.question == q]
        tp = predict(model, clf.encoder, q, exs, torch.device("cpu"))
        op = clf.predict(q, [(ex.text, ex.extra) for ex in exs])
        for a, (b, _n) in zip(tp, op, strict=True):
            worst = max(worst, max(abs(a[k] - b[k]) for k in a))
    assert worst < 0.01, worst


@pytest.mark.slow
def test_M05_T04_G3_p95_latency_under_150ms_per_question_cpu_batch_100(current_dir):
    eng = DecisionEngine(DecisionModelConfig(adapter_path=str(current_dir), device="cpu"))
    assert eng.model is not None
    pool = []
    for q in QUESTIONS:
        pool += [(q, ex.text, ex.extra) for ex in read_jsonl(DEFAULT_OUT / q / "dev.jsonl")]
    rng = random.Random(0)
    eng.decide_many(rng.sample(pool, 100))  # warm-up
    per_question_ms = []
    for _ in range(20):
        batch = rng.sample(pool, 100)
        t0 = time.perf_counter()
        eng.decide_many(batch)
        per_question_ms.append((time.perf_counter() - t0) * 1000 / len(batch))
    p95 = statistics.quantiles(per_question_ms, n=20)[-1]
    median = statistics.median(per_question_ms)
    print(f"p95 {p95:.1f} ms/question (CPU, batch 100); median {median:.1f}")
    assert p95 < 150.0
