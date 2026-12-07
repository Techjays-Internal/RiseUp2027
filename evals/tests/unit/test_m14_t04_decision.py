"""M14-T04 — decision model suite: three-system comparison, weakened base model."""

from __future__ import annotations

import pytest

from telltale_evals.services import CURRENT
from telltale_evals.suite import EvalContext
from telltale_evals.suites import decision as D

needs_model = pytest.mark.skipif(
    not (CURRENT / "meta.json").is_file(), reason="trained decision model not present"
)
needs_build = pytest.mark.skipif(
    not (D.M05_BUILD / "injection" / "dev.jsonl").is_file(),
    reason="M05 datasets not built (uv run python -m telltale_models.datasets.build)",
)


@needs_model
@needs_build
def test_M14_T04_G1_comparison_table_has_all_three_systems() -> None:
    result = D.decision_dev(EvalContext(fast=True))  # judge from the committed cache
    table = result.artifacts["tables"]["realistic"]
    for q in D.QUESTIONS:
        rows = table[q]
        assert rows["model"]["n"] > 0 and rows["rules"]["n"] > 0, q
        assert rows["judge"]["n"] > 0, f"{q}: no cached judge answers"
    names = {m.name for m in result.metrics}
    assert "realistic injection precision margin vs best baseline" in names
    assert any("model latency p95" in n for n in names)
    assert result.artifacts["model_version"]


@needs_model
@needs_build
def test_M14_T04_B1_weakened_base_model_scores_lower() -> None:
    res = D.weakened_comparison(per_question=30)
    dropped = 0
    for q in D.QUESTIONS:
        t, b = res[q]["trained"], res[q]["base"]
        if (b["precision"] or 0) < (t["precision"] or 0) or D._f1(b) < D._f1(t):
            dropped += 1
    assert dropped == len(D.QUESTIONS), res


def test_M14_T04_extra_judge_cache_items_are_keyed_and_costed() -> None:
    cache = D.load_judge_cache()
    assert cache, "judge cache empty"
    for row in cache.values():
        assert "error" in row or (0.0 <= row["p"] <= 1.0 and row["model"] == D.JUDGE_MODEL)


def test_M14_T04_extra_best_threshold_and_item_key() -> None:
    t, f = D.best_threshold([True, True, False, False], [0.9, 0.8, 0.3, 0.6])
    assert 0.6 < t <= 0.8 and f == 1.0
    assert D.item_key("injection", "x", None) == D.item_key("injection", "x", {})
