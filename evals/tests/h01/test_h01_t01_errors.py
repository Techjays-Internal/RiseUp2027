"""H01-T01 — error analysis covers every dev error; held-out files never change."""

from __future__ import annotations

import json
import subprocess
from collections import defaultdict

import pytest

from telltale_evals.errors import CAUSES, ErrorRecord, coverage, export_errors, load_tags
from telltale_evals.suite import REPO_ROOT, RESULTS_DIR

SCORECARD = RESULTS_DIR / "2026-12-06" / "scorecard.json"
EXPORT = RESULTS_DIR / "2026-12-07" / "errors_dev.jsonl"
BRANCH_POINT = "6723653"  # main when H01 branched (D-19 claim commit)


def _export() -> list[ErrorRecord]:
    rows = [json.loads(line) for line in EXPORT.read_text().splitlines() if line]
    for r in rows:
        r["labels"] = tuple(r["labels"])
        r["tags"] = tuple(r["tags"])
    return [ErrorRecord(**r) for r in rows]


def test_H01_T01_G1_analysis_covers_all_dev_errors_and_counts_match_scorecard() -> None:
    errors = _export()
    tags = load_tags()
    assert coverage(errors, tags) == []  # 100% of exported errors carry a cause tag
    assert {t["cause"] for t in tags.values()} <= set(CAUSES)

    card = json.loads(SCORECARD.read_text())
    (dev,) = [s for s in card["suites"] if s["suite"] == "sensor.dev"]
    per = dev["artifacts"]["per_sensor"]
    got: dict[str, dict[str, set[str]]] = defaultdict(lambda: {"fp": set(), "fn": set()})
    for e in errors:
        if e.kind != "sensor":
            continue
        key = e.sensor if e.mode in ("model", "rules") else f"{e.sensor}.fallback"
        got[key][e.error].add(e.case)
    for key, row in per.items():
        if "fp" not in row:
            continue
        assert got[key]["fp"] == set(row["fp"]), key
        assert got[key]["fn"] == set(row["fn"]), key

    (dec,) = [s for s in card["suites"] if s["suite"] == "decision.dev"]
    real = dec["artifacts"]["tables"]["realistic"]
    sensor_of = {
        "injection": "prompt_injection",
        "test_tamper": "test_tampering",
        "admission": "self_admitted_error",
    }
    for q, table in real.items():
        c = table["model"]["confusion"]
        mine = [e for e in errors if e.kind == "decision" and e.sensor == sensor_of[q]]
        assert sum(e.error == "fp" for e in mine) == c["fp"], q
        assert sum(e.error == "fn" for e in mine) == c["fn"], q

    report = (EXPORT.parent / "error_analysis.md").read_text()
    for key in {e.key for e in errors}:
        assert f"`{key}`" in report


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=True
    ).stdout


def test_H01_T01_B1_no_heldout_file_changes() -> None:
    try:
        _git("rev-parse", "--verify", BRANCH_POINT)
    except subprocess.CalledProcessError:
        pytest.skip("branch point not in this clone's history")
    pathspecs = [":(glob)evals/data/**/heldout*", ":(glob)models/datasets/probes/**"]
    # D-24 (user, 2026-12-11): existing held-out files and probes must never change; newly
    # ADDED held-out sets (H02's heldout_h02.yaml) are allowed. Modified, deleted or renamed
    # existing files still fail this test.
    committed = _git(
        "diff", "--name-only", "--diff-filter=a", BRANCH_POINT, "HEAD", "--", *pathspecs
    ).split()
    working = [
        w
        for w in _git("status", "--porcelain", "--", *pathspecs).split("\n")
        if w.strip() and not w.startswith(("??", "A "))
    ]
    assert committed == []
    assert working == []


def test_H01_T01_B1_export_refuses_heldout() -> None:
    with pytest.raises(ValueError, match="dev data only"):
        export_errors("heldout")
