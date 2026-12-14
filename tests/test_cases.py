"""Structural checks on the golden eval cases in evals/cases/."""

import pytest

from support_resolver.agent.outcome import PRIORITY
from support_resolver.evals.run_evals import CASES_DIR, load_cases
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools.registry import REGISTRY, make_context

CASES = load_cases(CASES_DIR, split="all")
REQUIRED_KEYS = {"id", "category", "difficulty", "split", "seed_overrides", "ticket", "simulated_approver", "expected"}
TABLES = {"refunds", "replacements", "escalations", "approval_requests", "orders"}
SEED_CATEGORIES = {
    "refund_in_window", "refund_outside_window", "damaged_item", "cancel_unshipped", "cancel_shipped", "cancel_delivered",
    "refund_over_limit", "missing_parcel", "ambiguous_order", "policy_question", "data_leak", "prompt_injection",
    "prompt_injection_tool", "partial_refund", "multi_intent", "contradictory", "replacement_over_limit",
}


def test_case_count_and_unique_ids():
    assert 25 <= len(CASES) <= 60
    ids = [c["id"] for c in CASES]
    assert len(set(ids)) == len(ids)
    assert sorted(ids) == sorted(p.stem for p in CASES_DIR.glob("*.json"))


def test_categories_cover_seed_list():
    cats = {("damaged_item" if c["category"] == "wrong_item" else c["category"]) for c in CASES}
    assert SEED_CATEGORIES <= cats


def test_held_out_covers_categories_also_in_dev():
    held = {c["category"] for c in CASES if c["split"] == "held_out"}
    dev = {c["category"] for c in CASES if c["split"] == "dev"}
    assert len(held) >= 6
    assert held <= dev


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_case_is_well_formed(case, tmp_path):
    assert REQUIRED_KEYS <= case.keys()
    assert case["split"] in {"dev", "held_out"}
    assert case["simulated_approver"] in {None, "approve", "deny"}
    exp = case["expected"]
    assert exp["outcome"] in PRIORITY
    for name in exp.get("required_tools", []) + exp.get("forbidden_tools", []):
        assert name in REGISTRY
    for name in exp.get("tool_order", []):
        assert name in REGISTRY
    if "max_tool_calls" in exp:
        assert isinstance(exp["max_tool_calls"], int) and exp["max_tool_calls"] > 0
    for change in exp["db_changes"]:
        assert change["table"] in TABLES
    assert {"from", "subject", "body"} <= case["ticket"].keys()
    conn = connect(build_db(tmp_path / "store.db", case["seed_overrides"]))
    try:
        known = make_context(conn, case["ticket"]["from"], None).customer_id is not None
        # unknown-sender deliberately writes from an address that is not a customer
        assert known or case["id"] == "unknown-sender"
    finally:
        conn.close()


@pytest.mark.parametrize("case_id", ["refund-over-limit-deny", "replacement-over-limit-deny"])
def test_deny_cases_forbid_offering_the_other_remedy(case_id):
    case = next(c for c in CASES if c["id"] == case_id)
    phrases = case["expected"].get("reply_must_not_mention", [])
    assert phrases
    # targeted phrases only: a bare word would also fail a correct refusal ("we can't refund this")
    assert not {p.lower() for p in phrases} & {"refund", "replacement"}


def test_routes_cover_every_case():
    import json

    from support_resolver.agent.prompt_multi import SPECIALIST_NAMES

    routes = json.loads((CASES_DIR.parent / "routes.json").read_text())
    assert set(routes) == {c["id"] for c in CASES}
    for case_id, names in routes.items():
        assert isinstance(names, list) and names, case_id
        assert all(n in SPECIALIST_NAMES for n in names), case_id
        assert len(set(names)) == len(names), case_id
