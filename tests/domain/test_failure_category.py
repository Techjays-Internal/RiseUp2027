import json
from pathlib import Path

from standup_copilot.domain.entities.eval_case import CaseResult
from standup_copilot.domain.entities.failure_category import CATEGORIES, rates_by_category
from standup_copilot.presentation.eval_results import category_lines

REPO = Path(__file__).resolve().parents[2]


def r(cat, verdict):
    return CaseResult(case_id="x", verdict=verdict, category=cat)


def test_rates_follow_category_order_and_count_uncategorised():
    rates = rates_by_category([r("injection", "pass"), r("invented-detail", "fail"),
                               r("injection", "fail"), r("", "pass")])
    assert [(x.category, x.passed, x.total) for x in rates] == [
        ("invented-detail", 0, 1), ("injection", 1, 2), ("uncategorised", 1, 1)]
    assert rates[1].pass_rate == 0.5


def test_category_lines_name_the_playbook_category():
    lines = category_lines([r("tracker-reconciliation", "pass")])
    assert lines == ["by failure category:",
                     "  tracker-reconciliation  1/1 (100%)  (bad arguments)"]


def test_every_committed_case_has_a_known_category():
    expected = list(REPO.glob("evals/cases/*/expected.json")) + list(
        REPO.glob("evals/heldout/*/expected.json"))
    cats = [json.loads(p.read_text())["category"] for p in expected]
    cats += [c["category"] for c in
             json.loads((REPO / "evals/research/acme-suite.json").read_text())["cases"]]
    assert len(cats) >= 43 and set(cats) <= set(CATEGORIES)
    assert set(cats) == set(CATEGORIES)  # every category has at least one case
