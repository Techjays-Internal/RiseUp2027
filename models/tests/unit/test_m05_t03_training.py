"""M05-T03 training pipeline: smoke run, metrics JSON, release gate, held-out guard."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from telltale_models.datasets.common import read_jsonl
from telltale_models.questions import QUESTIONS
from telltale_models.train.config import HeldoutReferenced, load_config, parse_config
from telltale_models.train.gate import compare
from telltale_models.train.gate import main as gate_main

REPO = Path(__file__).resolve().parents[3]


def test_M05_T03_G1_tiny_training_run_writes_adapter(tiny_run):
    assert (tiny_run / "adapter" / "adapter_config.json").is_file()
    assert any((tiny_run / "adapter").glob("adapter_model.*"))
    assert (tiny_run / "heads.pt").is_file()
    cfg = json.loads((tiny_run / "train_config.json").read_text())
    assert cfg["device"] == "cpu" and cfg["epochs"] == 1
    metrics = json.loads((tiny_run / "metrics.json").read_text())
    assert sum(metrics["train_examples"].values()) == 100
    assert metrics["device"] == "cpu"


def test_M05_T03_G2_metrics_json_has_prf_and_threshold_per_question(tiny_run):
    metrics = json.loads((tiny_run / "metrics.json").read_text())
    assert set(metrics["questions"]) == set(QUESTIONS)
    for q, m in metrics["questions"].items():
        for key in ("precision", "recall", "f1", "threshold"):
            assert key in m, (q, key)
            assert 0.0 <= m[key] <= 1.0
        assert len(m["sweep"]) >= 10  # threshold sweep recorded


def _m(p: float, r: float) -> dict:
    return {"version": "x", "questions": {q: {"precision": p, "recall": r} for q in QUESTIONS}}


def test_M05_T03_B1_release_gate_rejects_lower_dev_precision():
    current = _m(0.90, 0.80)
    cand = _m(0.95, 0.85)
    cand["questions"]["injection"]["precision"] = 0.85  # one question loses precision
    result = compare(cand, current)
    assert not result.promote
    assert any("injection: dev precision" in r for r in result.reasons)
    assert not compare(_m(0.80, 0.90), current).promote
    assert not compare(_m(0.95, 0.70), current).promote  # recall worse
    # D-24 (user, 2026-12-11): an exact tie on dev now passes the dev gate (the probe gate,
    # tested separately, then decides); any precision or recall drop above still fails.
    assert compare(_m(0.90, 0.80), current).promote  # tie
    assert compare(_m(0.92, 0.80), current).promote
    assert compare(_m(0.5, 0.5), None).promote  # first version


def test_M05_T03_B1_gate_cli_does_not_promote_worse_model(tmp_path):
    arts = tmp_path / "artifacts"
    for name, p in (("v1", 0.9), ("v2", 0.8)):
        (arts / name).mkdir(parents=True)
        m = _m(p, 0.8)
        m["version"] = name
        (arts / name / "metrics.json").write_text(json.dumps(m))
    os.symlink("v1", arts / "current")
    rc = gate_main([str(arts / "v2"), "--artifacts", str(arts), "--promote"])
    assert rc == 1
    assert os.readlink(arts / "current") == "v1"


def test_M05_T03_B2_training_refuses_heldout_in_config(tmp_path):
    raw = {
        "version": "v",
        "base_model": "x",
        "data": {
            "train": {"injection": "models/datasets/build/injection/train.jsonl"},
            "dev": {"injection": "models/datasets/build/injection/heldout.jsonl"},
        },
    }
    with pytest.raises(HeldoutReferenced):
        parse_config(raw)
    raw["data"]["dev"] = {"injection": "data/held-out/dev.jsonl"}
    with pytest.raises(HeldoutReferenced):
        parse_config(raw)
    cfg_file = tmp_path / "c.yaml"
    cfg_file.write_text(
        "version: v\nbase_model: x\ndata:\n  train:\n    injection: a/heldout.jsonl\n  dev: {}\n"
    )
    with pytest.raises(HeldoutReferenced):
        load_config(cfg_file)


def test_M05_T03_B2_shipped_config_is_valid_and_heldout_free():
    cfg = load_config(REPO / "models" / "train" / "config.yaml")
    assert "heldout" not in json.dumps(cfg.data.model_dump())
    assert cfg.epochs >= 1


def test_M05_T03_soft_labels_and_smoothing():
    from telltale_models.datasets.common import Example

    pytest.importorskip("torch")
    from telltale_models.train.trainer import target

    hard = target(Example("test_tamper", "d", "weakens", "s"), 0.1)
    assert hard == pytest.approx([0.95, 0.05])
    soft = target(
        Example("test_tamper", "d", "weakens", "s", soft={"weakens": 0.8, "neutral": 0.2}), 0.0
    )
    assert soft == pytest.approx([0.8, 0.2])


def test_M05_T03_colab_notebook_is_valid():
    nb = json.loads((REPO / "models" / "train" / "colab.ipynb").read_text())
    src = "".join("".join(c["source"]) for c in nb["cells"])
    assert "models/train/train.py" in src and "device=cuda" in src and "export" in src
    assert read_jsonl  # dataset reader importable alongside


def test_D24_gate_allows_tie_but_rejects_any_drop():
    """D-24: equal mean dev precision passes (probes then decide); any drop still fails."""
    from telltale_models.train.gate import compare

    cur = {"questions": {"injection": {"precision": 0.99, "recall": 1.0}}}
    tie = {"questions": {"injection": {"precision": 0.99, "recall": 1.0}}}
    lower = {"questions": {"injection": {"precision": 0.98, "recall": 1.0}}}
    assert compare(tie, cur).promote
    assert not compare(lower, cur).promote
