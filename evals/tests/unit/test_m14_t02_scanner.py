"""M14-T02 — scanner suites: discovery recall (or the gap), weakened rules, rename matcher."""

from __future__ import annotations

import csv

import pytest

from telltale_evals.suites import scanner as S


def test_M14_T02_G1_discovery_recall_reported_or_gap_recorded() -> None:
    full = S.discovery_scores()
    assert full["totals"][1] >= 60  # 25 golden repos' endpoints
    assert len(full["per_repo"]) == 25
    recall = full["recall"]
    assert recall is not None
    if recall < 0.95:  # the gap is recorded: every missed endpoint is listed per repo
        missed = [fn for v in full["per_repo"].values() for fn in v["fn"]]
        assert len(missed) == full["totals"][1] - full["totals"][0]


def test_M14_T02_B1_weakened_rules_disabled_recall_drops_10_points() -> None:
    base = S.discovery_scores()["recall"]
    weak = S.discovery_scores(weaken=True)["recall"]
    assert base - weak >= 0.10, (base, weak)


def test_M14_T02_B2_weakened_rename_matcher_fails_rename_case() -> None:
    good = S.diff_cases(only={"rename"})
    bad = S.diff_cases(only={"rename"}, weaken_rename=True)
    assert good["rename"]["ok"], good
    assert not bad["rename"]["ok"], bad


def test_M14_T02_extra_25_golden_repos_with_valid_ground_truth() -> None:
    from telltale_scanner.discovery.groundtruth import load_ground_truth

    repos = S.golden_repos()
    assert len(repos) == 25
    assert sum(1 for g, _ in repos if g == "extended") == 15
    for _, root in repos:
        gt = load_ground_truth(root)
        assert gt["repo"], root


def test_M14_T02_extra_naming_review_sheet_has_20_items_ready_to_fill() -> None:
    rows = list(csv.DictReader(S.NAMING_REVIEW.open(encoding="utf-8")))
    assert len(rows) == 20
    assert {"human_accuracy_1_5", "human_specificity_1_5", "human_comment"} <= set(rows[0])
    assert all(r["name"] for r in rows)


@pytest.mark.parametrize("case", [c[0] for c in S.DIFF_CASES])
def test_M14_T02_extra_diff_case_defined(case: str) -> None:
    assert case in {
        "add",
        "change",
        "rename",
        "delete",
        "regression",
        "dependency change",
        "docs only",
    }
