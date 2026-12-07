"""H02-T03 — D-21 model-only bar tuned on a labelled dev slice of rule-missed injections."""

from __future__ import annotations

import json

import pytest
import yaml

from telltale_evals import h02_tuning as t
from telltale_evals.suite import REPO_ROOT

RES = REPO_ROOT / "evals/results/2026-12-11/h02"
CAND = json.loads((REPO_ROOT / "models/metrics/h02/candidate.json").read_text())


def test_H02_T03_slice_is_dev_only_and_labelled() -> None:
    sl = t.load_slice()
    dev = yaml.safe_load((REPO_ROOT / "evals/data/sensors/prompt_injection/dev.yaml").read_text())
    labels = {c["id"]: bool(c["expect"]) for c in dev["cases"]}
    assert sl and all(k in labels and labels[k] == v for k, v in sl.items())
    assert sum(sl.values()) >= 30  # enough rule-missed injections to tune on
    assert yaml.safe_load(t.SLICE.read_text())["split"] == "dev"


def test_H02_T03_G1_model_only_tier_raises_slice_recall_at_precision_085() -> None:
    rep = json.loads((RES / f"h02_model_only_{CAND['candidate']}.json").read_text())
    off = next(r for r in rep["rows"] if r["model_only_threshold"] > 1.0)
    best = rep["chosen"]
    assert rep["target_met"] is True
    assert best["slice_precision"] >= 0.85 and best["dev_precision"] >= 0.85
    assert best["slice_recall"] > (off["slice_recall"] or 0.0) + 0.5
    assert best["model_version"] == CAND["candidate"]


def test_H02_T03_bar_is_in_config_not_code() -> None:
    from telltale_sensors.config import PLUGIN_DEFAULTS, load_sensor_config

    shipped = yaml.safe_load((REPO_ROOT / "sensors/config.yaml").read_text())
    bar = shipped["sensors"]["prompt_injection"]["cascade"]["model_only_threshold"]
    assert bar == CAND["model_only_threshold"] == 0.8
    assert PLUGIN_DEFAULTS["prompt_injection"]["cascade"]["model_only_threshold"] == bar
    sec = load_sensor_config().sensors["prompt_injection"].model_dump()
    assert sec["cascade"]["model_only_threshold"] == bar


def test_H02_T03_tuning_never_reads_heldout() -> None:
    src = (REPO_ROOT / "evals/src/telltale_evals/h02_tuning.py").read_text()
    assert '"heldout' not in src and "heldout_h02" not in src


@pytest.mark.parametrize("seed", ["s13", "s23"])
def test_H02_T03_two_full_finetune_seeds_were_trained_and_compared(seed) -> None:
    sel = json.loads((REPO_ROOT / "models/metrics/h02/selection.json").read_text())
    (r,) = [x for x in sel["results"] if x["version"] == f"tt-mbert-0.6-full-{seed}"]
    assert r["setup"] == "full-modernbert-base"
    assert max(r["p95_ms"].values()) < 150.0  # decide budget
    assert "probes: no regression vs served, floors met" in r["gate_reasons"]
