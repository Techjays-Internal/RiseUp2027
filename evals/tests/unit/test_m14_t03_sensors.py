"""M14-T03 — sensor suites: a row per sensor, weakened systems score lower."""

from __future__ import annotations

import pytest

from telltale_evals.runner import discover_suites
from telltale_evals.sensorsets import SENSORS, contexts, load_cases
from telltale_evals.suite import REGISTRY, EvalContext
from telltale_evals.suites import sensors as S


@pytest.fixture
def quick(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELLTALE_EVALS_CASE_LIMIT", "4")


def test_M14_T03_G1_scorecard_has_a_row_for_each_of_the_7_sensors(quick) -> None:
    result = S.sensor_dev(EvalContext())
    names = {m.name for m in result.metrics}
    for sensor in SENSORS:
        assert f"{sensor} precision" in names and f"{sensor} recall" in names, sensor
        assert f"{sensor} latency p95" in names
    for sensor in ("prompt_injection", "test_tampering", "self_admitted_error"):
        assert f"{sensor} precision (rule fallback)" in names  # decision-model sensors
    assert "model_version" in result.artifacts


def test_M14_T03_B1_weakened_no_aws_pattern_secret_recall_drops() -> None:
    assert S.secret_recall(weaken=True) < S.secret_recall(weaken=False)


def test_M14_T03_B2_weakened_loop_threshold_1000_recall_near_zero() -> None:
    assert S.loop_recall(None) > 0.5
    assert S.loop_recall(1000) <= 0.05


def test_M14_T03_B3_weakened_session_resolver_skipped_grouping_fails() -> None:
    good, bad = S.session_grouping(False), S.session_grouping(True)
    assert good["accuracy"] == 1.0 and good["spans"] >= 12
    assert bad["accuracy"] < 1.0


def test_M14_T03_extra_every_set_loads_and_builds_spans() -> None:
    for sensor in SENSORS:
        for split in ("dev", "heldout"):
            cases = load_cases(sensor, split)
            assert len(cases) >= 10, (sensor, split)
            assert any(c.expect for c in cases) and any(not c.expect for c in cases)
            for c in cases:
                assert list(contexts(c)), c.id


def test_M14_T03_extra_heldout_suite_registered_and_gated() -> None:
    discover_suites()
    assert REGISTRY["sensor.heldout"].heldout and not REGISTRY["sensor.dev"].heldout
    assert REGISTRY["sensor.rules.dev"].fast and REGISTRY["sensor.weakened"].fast
