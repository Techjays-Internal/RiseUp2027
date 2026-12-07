"""H01-T06 — before/after scorecard: targets met or each gap listed per sensor."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_evals import h01_report as H

REPO = Path(__file__).resolve().parents[3]


def _card(values: dict[str, dict[str, float]]) -> dict:
    metrics = []
    names = {
        "precision": "{s} precision",
        "recall": "{s} recall",
        "high_precision": "{s} precision (high severity)",
        "high_recall": "{s} recall (high severity)",
    }
    for s, kv in values.items():
        for k, v in kv.items():
            metrics.append({"name": names[k].format(s=s), "value": v, "ci": [v - 0.1, v]})
    return {"suites": [{"suite": "sensor.dev", "metrics": metrics}]}


def test_H01_T06_G1_scorecard_lists_each_gap_per_sensor() -> None:
    good = {"precision": 0.9, "recall": 0.9, "high_precision": 1.0, "high_recall": 0.8}
    bad = {"precision": 0.8, "recall": 0.9, "high_precision": 0.9, "high_recall": 0.5}
    after = H.sensor_metrics(_card({"secret_leak": good, "prompt_injection": bad}))
    g = H.gaps(after)
    assert "secret_leak" not in g
    assert any("high-severity precision 0.90" in x for x in g["prompt_injection"])
    assert any("high-severity recall 0.50" in x for x in g["prompt_injection"])
    assert any("overall precision 0.80" in x for x in g["prompt_injection"])
    md = H.table(H.sensor_metrics(_card({"secret_leak": good})), after)
    assert "| prompt_injection |" in md and "[0.80, 0.90]" in md


def test_H01_T06_G1_committed_scorecard_meets_targets_or_lists_gaps() -> None:
    found = sorted(REPO.glob("evals/results/*/h01_scorecard.json"))
    if not found:
        pytest.skip("H01 scorecard not generated yet")
    data = json.loads(found[-1].read_text())
    for s, m in data["after"].items():
        hp = (m.get("high_precision") or [None])[0]
        hr = (m.get("high_recall") or [None])[0]
        no_high_cases = hp is None and hr is None  # e.g. loop_detector: nothing high-labelled
        met = no_high_cases or (
            hp is not None and hp >= H.HIGH_P and (hr is None or hr >= H.HIGH_R)
        )
        assert met or data["gaps"].get(s), s  # every miss is listed as a gap


def test_H01_T06_G1_sensor_without_high_cases_is_not_a_gap() -> None:
    after = H.sensor_metrics(_card({"loop_detector": {"precision": 1.0, "recall": 0.8}}))
    assert "loop_detector" not in H.gaps(after)
    none_high = H.sensor_metrics(_card({"prompt_injection": {"precision": 1.0,
                                                             "high_recall": 0.0}}))  # fmt: skip
    assert "no high-severity findings on dev" in H.gaps(none_high)["prompt_injection"]
