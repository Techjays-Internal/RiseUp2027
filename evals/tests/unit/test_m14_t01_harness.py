"""M14-T01 — eval harness: suites, metrics, held-out gating, crash isolation."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from telltale_evals import metrics as M
from telltale_evals.runner import load_targets, run_suites, score_metric, write_scorecard
from telltale_evals.suite import (
    REPO_ROOT,
    EvalContext,
    HeldoutRefused,
    Metric,
    Suite,
    SuiteResult,
)


def _dummy(ctx: EvalContext) -> SuiteResult:
    r = SuiteResult()
    r.add("score", 0.8, target="dummy.score")
    r.add("info", 3, note="reported only")
    r.weakened("broken score", 0.8, 0.1, passed=True, note="broken variant scores lower")
    return r


def _crash(ctx: EvalContext) -> SuiteResult:
    raise RuntimeError("boom")


def _bad(ctx: EvalContext) -> SuiteResult:
    r = SuiteResult()
    r.add("score", 0.2, target="dummy.score")
    return r


def test_M14_T01_G1_dummy_suite_scorecard_with_metrics_and_pass_fail(tmp_path: Path) -> None:
    suites = [Suite("dummy.good", _dummy), Suite("dummy.bad", _bad)]
    card = run_suites(suites, EvalContext(out_dir=tmp_path))
    good, bad = card["suites"]
    assert good["status"] == "ok" and bad["status"] == "fail"
    rows = {r["name"]: r for r in good["metrics"]}
    assert rows["score"]["status"] == "PASS" and rows["score"]["target_text"] == ">=0.5"
    assert rows["info"]["status"] == "REPORT"
    assert rows["broken score"]["status"] == "PASS" and rows["broken score"]["weakened"]
    assert bad["metrics"][0]["status"] == "FAIL"
    assert card["summary"]["targets_pass"] == 1 and card["summary"]["targets_total"] == 2
    md = write_scorecard(card, tmp_path)
    assert md.name == "scorecard.md" and "| dummy.good | score | 0.800 | >=0.5 | PASS |" in (
        md.read_text()
    )
    data = json.loads((md.parent / "scorecard.json").read_text())
    assert data["suites"][0]["suite"] in {"dummy.good", "dummy.bad"}


def test_M14_T01_G2_metrics_match_hand_computed_toy_confusion() -> None:
    # 6 TP, 2 FP, 10 TN, 2 FN
    pairs = [(True, True)] * 6 + [(False, True)] * 2 + [(False, False)] * 10 + [(True, False)] * 2
    c = M.Confusion.from_pairs(pairs)
    assert (c.tp, c.fp, c.tn, c.fn) == (6, 2, 10, 2)
    assert M.precision(c) == pytest.approx(0.75)
    assert M.recall(c) == pytest.approx(0.75)
    assert M.f1(c) == pytest.approx(0.75)
    assert M.fpr(c) == pytest.approx(2 / 12)
    assert M.accuracy(c) == pytest.approx(16 / 20)
    assert M.precision(M.Confusion(0, 0, 5, 0)) is None  # nothing predicted
    lo, hi = M.bootstrap_ci(pairs, M.precision)
    assert lo <= 0.75 <= hi and lo > 0.3 and hi <= 1.0
    assert M.bootstrap_ci(pairs, M.precision) == (lo, hi)  # seeded: deterministic
    lat = M.latency_summary([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    assert lat["p50"] == pytest.approx(5.5) and lat["max"] == 10
    assert M.percentile([10, 20], 95) == pytest.approx(19.5)


def test_M14_T01_B1_heldout_suite_without_flag_refused(tmp_path: Path) -> None:
    held = Suite("dummy.heldout", _dummy, heldout=True)
    log = tmp_path / "log.jsonl"
    with pytest.raises(HeldoutRefused, match="--heldout"):
        run_suites([held], EvalContext(out_dir=tmp_path), explicit=True, heldout_log=log)
    assert not log.exists()
    # in an all-suites run it is skipped, not run
    card = run_suites([held], EvalContext(out_dir=tmp_path), heldout_log=log)
    assert card["suites"][0]["status"] == "skipped" and not log.exists()
    # with --heldout it runs and the use is logged
    card = run_suites([held], EvalContext(heldout=True), explicit=True, heldout_log=log)
    assert card["suites"][0]["status"] == "ok"
    entry = json.loads(log.read_text().splitlines()[0])
    assert entry["suite"] == "dummy.heldout"


def test_M14_T01_B1_cli_refuses_heldout_suite_without_flag() -> None:
    proc = subprocess.run(
        [sys.executable, "evals/run.py", "--suite", "sensor.heldout", "--no-write"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "--heldout" in proc.stderr


def test_M14_T01_B2_suite_crash_reported_as_error_others_run(tmp_path: Path) -> None:
    suites = [Suite("dummy.crash", _crash), Suite("dummy.good", _dummy)]
    card = run_suites(suites, EvalContext(out_dir=tmp_path))
    crash, good = card["suites"]
    assert crash["status"] == "error" and "RuntimeError: boom" in crash["error"]
    assert good["status"] == "ok"
    assert card["summary"]["errors"] == 1
    md = write_scorecard(card, tmp_path).read_text()
    assert "| dummy.crash | — | — | — | ERROR | RuntimeError: boom |" in md


def test_M14_T01_extra_targets_file_covers_technical_doc_measures() -> None:
    t = load_targets()
    for key in (
        "scanner.discovery.recall",
        "sensor.secret_leak.precision",
        "perf.call_to_alert_ms",
        "perf.sdk_overhead_p95_ms",
        "perf.proxy_overhead_p95_ms",
        "perf.decision_ms_per_question",
        "perf.ingest_spans_per_s",
        "perf.full_scan_s",
        "perf.diff_scan_s",
        "perf.storage_bytes_per_span",
        "perf.scan_cost_usd",
    ):
        assert key in t, key
    assert t["sensor.secret_leak.precision"]["value"] == 0.95


def test_M14_T01_extra_tolerance_and_gap_scoring() -> None:
    t = {"x": {"op": ">=", "value": 0.95, "tolerance": 0.02}}
    assert score_metric(Metric("m", 0.94, target="x"), t) == "FAIL"
    assert score_metric(Metric("m", 0.94, target="x"), t, tolerance=True) == "PASS"
    assert score_metric(Metric("m", 0.92, target="x"), t, tolerance=True) == "FAIL"
    assert score_metric(Metric("m", None, target="x"), t) == "GAP"
    assert score_metric(Metric("m", 1.0, target="missing"), t) == "ERROR"
