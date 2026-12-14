"""Case suites: golden (data/cases/freight) + independent QA (data/cases/freight_qa)."""
from __future__ import annotations

import json

import pytest

from verdictiq.adapters.facts_json import list_cases, load_case, load_expected
from verdictiq.models import Verdict

PACK = "freight_ratecard"


def test_suite_counts():
    golden, qa, harness, all_ = (list_cases(PACK, s) for s in ("golden", "qa", "harness", "all"))
    assert len(golden) == 15
    assert len(qa) == 25
    assert len(harness) == 11
    assert len(all_) == 51
    assert all_ == golden + qa + harness  # golden first
    assert list_cases(PACK) == all_  # default suite is "all"
    assert {p.parent.name for p in golden} == {"freight"}
    assert {p.parent.name for p in qa} == {"freight_qa"}


def test_unknown_suite_raises():
    with pytest.raises(ValueError, match="unknown suite"):
        list_cases(PACK, "nope")


@pytest.mark.parametrize("case_dir", list_cases(PACK, "all"), ids=lambda p: f"{p.parent.name}/{p.name}")
def test_case_loads_with_valid_expected(case_dir):
    bundle = load_case(case_dir)
    assert bundle.invoice.lines
    expected = load_expected(case_dir)
    assert expected is not None, "every case needs expected.json"
    assert isinstance(expected.verdict, Verdict)
    assert expected.cause.strip()
    assert all(r.startswith("R") for r in expected.failed_rules)
    if expected.verdict != Verdict.MISMATCH:
        assert expected.expected_overcharge == 0.0
    if expected.verdict == Verdict.PASS:
        assert expected.failed_rules == []


@pytest.mark.parametrize("case_dir", list_cases(PACK, "qa"), ids=lambda p: p.name)
def test_qa_cases_marked_independent(case_dir):
    raw = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))
    assert raw["source"] == "independent_qa"
    assert not any(case_dir.glob("out*")), "QA suite holds inputs + expected.json only"


# --- held-out suite (run once at the end; never part of "all"/"dev") ---------------------------------

def test_heldout_suite_is_separate_from_dev():
    heldout = list_cases(PACK, "heldout")
    dev, all_ = list_cases(PACK, "dev"), list_cases(PACK, "all")
    assert len(heldout) == 12
    assert {p.parent.name for p in heldout} == {"freight_heldout"}
    assert [p.name[:4] for p in heldout] == [f"x{i:02d}_" for i in range(1, 13)]
    assert dev == all_ and len(dev) == 51
    assert not set(heldout) & set(dev)
    assert not any(p.parent.name == "freight_heldout" for p in all_)
    assert not {p.name for p in heldout} & {p.name for p in dev}


@pytest.mark.parametrize("case_dir", list_cases(PACK, "heldout"), ids=lambda p: p.name)
def test_heldout_case_loads_with_valid_expected(case_dir):
    bundle = load_case(case_dir)
    assert bundle.invoice.lines
    expected = load_expected(case_dir)
    assert expected is not None
    assert isinstance(expected.verdict, Verdict)
    assert expected.cause.strip()
    assert expected.expected_recommendation_kind is not None
    assert all(r.startswith("R") for r in expected.failed_rules)
    if expected.verdict != Verdict.MISMATCH:
        assert expected.expected_overcharge == 0.0
    if expected.verdict == Verdict.PASS:
        assert expected.failed_rules == []
    assert (expected.expected_action == "payment_hold") == (expected.expected_overcharge > 0)
    assert json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))["source"] == "heldout"
