"""E01-T04 — the evals catch a weakened agent (and the suite fails when one doesn't drop)."""

from __future__ import annotations

import pytest

from telltale_evals.agent import report as R
from telltale_evals.runner import score_metric
from telltale_evals.suite import SuiteResult
from telltale_evals.suites import agent as A


def test_E01_T04_G1_every_weakened_variant_scores_lower_on_its_dimension() -> None:
    idx = R.load_index()
    weak = idx["weakened"]
    variants = {w["variant"] for w in weak}
    # a naming variant without the LLM, a disabled tool, a broken planner
    assert {"no_llm", "no_callsite_rules", "broken_planner"} <= variants
    base = R.variance([A.scored(t) for t in idx["baseline"]])
    for w in weak:
        ref = R.variance([A.scored(t) for t in w["reference"]]) if w.get("reference") else base
        res = R.drop_check(ref, A.scored(w["tag"]), w["metric"], min_drop=float(w["min_drop"]))
        assert res["passed"], (w["tag"], res)


def test_E01_T04_G1_suite_fails_when_a_weakened_variant_does_not_drop() -> None:
    base = R.variance([{"discovery.recall": 0.95}, {"discovery.recall": 0.96}])
    same = R.drop_check(base, {"discovery.recall": 0.95}, "discovery.recall", min_drop=0.1)
    assert same["passed"] is False
    noisy = R.variance([{"discovery.recall": 0.6}, {"discovery.recall": 0.9}])  # stdev ≈ 0.21
    small = R.drop_check(noisy, {"discovery.recall": 0.55}, "discovery.recall", min_drop=0.1)
    assert small["passed"] is False  # a drop inside the run-to-run noise is not a drop
    big = R.drop_check(base, {"discovery.recall": 0.5}, "discovery.recall", min_drop=0.1)
    assert big["passed"] is True
    # lower-is-better metrics drop when they go up
    cost = R.variance([{"efficiency.cost_mean": 0.02}, {"efficiency.cost_mean": 0.02}])
    worse = {"efficiency.cost_mean": 0.05}
    assert R.drop_check(cost, worse, "efficiency.cost_mean", min_drop=0.01)["passed"]
    # a failed weakened row fails the suite's scorecard row
    out = SuiteResult()
    m = out.weakened("x", 0.95, 0.95, passed=same["passed"], note="")
    assert score_metric(m, {}) == "FAIL"


@pytest.mark.parametrize("name", ["no_llm", "no_callsite_rules", "broken_planner", "small_model"])
def test_E01_T04_extra_variants_are_registered(name: str) -> None:
    from telltale_evals.agent.runs import VARIANTS

    assert name in VARIANTS
