"""H02-T04 — before/after scorecard and the one logged held-out run."""

from __future__ import annotations

import json

from telltale_evals import h02_report as rep
from telltale_evals.suite import REPO_ROOT

RES = REPO_ROOT / "evals/results/2026-12-11"
PROGRESS = (REPO_ROOT / "docs/progress/H02.md").read_text()


def _card(name: str) -> dict:
    return json.loads((RES / "h02" / f"{name}_scorecard.json").read_text())


def test_H02_T04_dev_before_after_with_bootstrap_cis() -> None:
    for name in ("before_dev", "after_dev"):
        m = rep.sensor_metrics(_card(name), "sensor.dev")
        for s in rep.SENSORS:
            v, ci, _ = m[s]["precision"]
            assert v is not None and ci and ci[0] <= v <= ci[1], (name, s)
    summary = json.loads((RES / "h02_dev_scorecard.json").read_text())["summary"]
    assert summary["recall"]["after"] > summary["recall"]["before"]
    assert summary["high_precision"]["after"] >= summary["high_precision"]["before"]


def test_H02_T04_heldout_run_logged_once_per_system() -> None:
    log = [json.loads(x) for x in (REPO_ROOT / "evals/results/heldout_log.jsonl").read_text()
           .splitlines() if x.strip()]  # fmt: skip
    h02 = [x for x in log if x["suite"] == "sensor.heldout_h02"]
    assert len(h02) == 2  # before (main + tt-mbert-0.5) and after (H02 + candidate), one run
    for name in ("before_heldout", "after_heldout"):
        assert any(b["suite"] == "sensor.heldout_h02" for b in _card(name)["suites"])


def test_H02_T04_G1_heldout_focus_targets_met_or_gap_explained() -> None:
    after = rep.sensor_metrics(_card("after_heldout"), "sensor.heldout_h02")
    gaps = rep.heldout_check(after)
    assert gaps["prompt_injection"] == []  # recall >= 0.70, no high-severity precision loss
    for sensor, g in gaps.items():
        if g:
            assert f"held-out gap {sensor}" in PROGRESS, sensor
    pooled = rep.h01.pooled(after, "high_precision")
    assert pooled is not None and pooled >= 0.95
