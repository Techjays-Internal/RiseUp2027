"""H03-T05 (eval level): cost and latency per golden run add up, and reach the scorecard."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_evals import h03_golden as h
from telltale_evals.suite import EvalContext


def _rec(repo: str, cost: float, wall: float, calls: int, node_cost: dict[str, float]) -> dict:
    return {
        "group": "golden",
        "repo": repo,
        "status": "succeeded",
        "cost_usd": cost,
        "wall_s": wall,
        "llm_calls": calls,
        "tokens_in": 10 * calls,
        "tokens_out": calls,
        "by_node": {
            n: {"calls": 1, "cost_usd": c, "tokens_in": 10, "tokens_out": 1, "wall_ms": 5.0}
            for n, c in node_cost.items()
        },
        "failures": [],
    }


def test_H03_T05_G1_extra_summary_totals_add_up() -> None:
    runs = {
        "golden/a": _rec("a", 0.03, 10.0, 2, {"name": 0.01, "patch": 0.02}),
        "golden/b": _rec("b", 0.01, 30.0, 1, {"name": 0.01}),
        "golden/c": _rec("c", 0.0, 2.0, 0, {}),  # rules only: zero, not missing
    }
    s = h.summarize(runs)
    assert s["runs"] == 3 and s["llm_calls"] == 3
    assert s["cost_usd"]["total"] == pytest.approx(0.04)
    assert s["cost_usd"]["avg"] == pytest.approx(0.04 / 3, abs=1e-4)
    assert s["cost_usd"]["p95"] == pytest.approx(0.03)
    assert s["wall_s"]["avg"] == pytest.approx(14.0) and s["wall_s"]["p95"] == pytest.approx(30.0)
    assert sum(b["cost_usd"] for b in s["by_node"].values()) == pytest.approx(0.04)
    assert s["by_node"]["name"]["calls"] == 2


def test_H03_T05_extra_scorecard_suite_reads_the_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from telltale_evals.suites import h03 as suite_mod

    runs = {"golden/a": _rec("a", 0.02, 12.0, 2, {"name": 0.02})}
    (tmp_path / "runs_after.json").write_text(json.dumps(runs))
    (tmp_path / "summary.json").write_text(json.dumps(h.build_summary(tmp_path)))
    monkeypatch.setattr(suite_mod, "DATA", tmp_path)
    res = suite_mod.harness_own_agent(EvalContext())
    m = {x.name: x.value for x in res.metrics}
    assert m["harness.cost_per_run.avg_usd"] == pytest.approx(0.02)
    assert m["harness.latency_per_run.p95_s"] == pytest.approx(12.0)
    lines = h.evals_section(tmp_path)
    assert any(ln.startswith("| after | 1 |") and "$0.0200" in ln for ln in lines)
