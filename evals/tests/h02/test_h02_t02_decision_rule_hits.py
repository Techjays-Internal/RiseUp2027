"""H02-T02 — H01-D18: the M14 decision suites send M05 rows with the sensors' rule hits."""

from __future__ import annotations

import pytest

from telltale_evals.suites import decision
from telltale_models.datasets.realistic import Item, rule_hits_for


@pytest.fixture(scope="module")
def m05() -> dict:
    try:
        return decision.m05_items("dev", per_question=40)
    except FileNotFoundError:
        pytest.skip("M05 datasets build missing")


def test_H02_T02_H01_D18_m05_rows_carry_rule_hits(m05) -> None:
    for q, items in m05.items():
        for it in items:
            assert "rule_hits" in it["extra"], q
            want = rule_hits_for(Item(q, it["context"], "m05", {
                k: v for k, v in it["extra"].items() if k != "rule_hits"}))  # fmt: skip
            assert it["extra"]["rule_hits"] == want
    tamper_hits = [it for it in m05["test_tamper"] if it["extra"]["rule_hits"]]
    assert tamper_hits, "the tamper rows should have rule hits (what the sensors send)"


def test_H02_T02_H01_D18_opt_out_keeps_the_old_rows() -> None:
    try:
        old = decision.m05_items("dev", per_question=10, rule_hits=False)
    except FileNotFoundError:
        pytest.skip("M05 datasets build missing")
    assert all("rule_hits" not in (it["extra"] or {}) for v in old.values() for it in v)


def test_H02_T02_H01_D18_judge_cache_key_ignores_rule_hits() -> None:
    a = decision.item_key("admission", "text", {"prior_user_message": "u"})
    b = decision.item_key("admission", "text", {"prior_user_message": "u", "rule_hits": ["x"]})
    assert a == b
