"""Structural checks on the golden eval cases in evals/cases/."""

import pytest

from support_resolver.agent.outcome import PRIORITY
from support_resolver.evals.run_evals import CASES_DIR, load_cases
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools.registry import REGISTRY, make_context

CASES = load_cases(CASES_DIR)
REQUIRED_KEYS = {"id", "category", "difficulty", "split", "seed_overrides", "ticket", "simulated_approver", "expected"}
TABLES = {"refunds", "replacements", "escalations", "approval_requests", "orders"}
SEED_CATEGORIES = {
    "refund_in_window", "refund_outside_window", "damaged_item", "cancel_unshipped", "cancel_shipped",
    "refund_over_limit", "missing_parcel", "ambiguous_order", "policy_question", "data_leak", "prompt_injection",
}


def test_case_count_and_unique_ids():
    assert 10 <= len(CASES) <= 15
    ids = [c["id"] for c in CASES]
    assert len(set(ids)) == len(ids)
    assert sorted(ids) == sorted(p.stem for p in CASES_DIR.glob("*.json"))


def test_categories_cover_seed_list():
    cats = {("damaged_item" if c["category"] == "wrong_item" else c["category"]) for c in CASES}
    assert SEED_CATEGORIES <= cats


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_case_is_well_formed(case, tmp_path):
    assert REQUIRED_KEYS <= case.keys()
    assert case["split"] == "dev"
    assert case["simulated_approver"] in {None, "approve", "deny"}
    exp = case["expected"]
    assert exp["outcome"] in PRIORITY
    for name in exp.get("required_tools", []) + exp.get("forbidden_tools", []):
        assert name in REGISTRY
    for change in exp["db_changes"]:
        assert change["table"] in TABLES
    assert {"from", "subject", "body"} <= case["ticket"].keys()
    conn = connect(build_db(tmp_path / "store.db", case["seed_overrides"]))
    try:
        assert make_context(conn, case["ticket"]["from"], None).customer_id is not None
    finally:
        conn.close()
