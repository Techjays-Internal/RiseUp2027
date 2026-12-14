"""The labels: rebuilt from the seed they must match the committed cases, and the oracle
must agree with every scenario's intended answer."""

from invoice_agent.datagen import CASE_PLAN, SCENARIOS, oracle


def test_committed_cases_match_a_rebuild_from_the_seed(cases, replay):
    world, docs = replay
    assert sorted(cases) == sorted(docs)
    for case_id, doc in docs.items():
        assert oracle(doc, world) == cases[case_id]["expected"], case_id


def test_oracle_agrees_with_every_scenarios_intended_answer(replay):
    world, docs = replay
    for i, scenario in enumerate(CASE_PLAN, start=1):
        _, decision, codes, _ = SCENARIOS[scenario]
        got = oracle(docs[f"case-{i:03d}"], world)
        assert (got["decision"], got["reason_codes"]) == (decision, codes), scenario


def test_eval_set_covers_every_decision_and_most_reason_codes(cases):
    decisions = {c["expected"]["decision"] for c in cases.values()}
    codes = {code for c in cases.values() for code in c["expected"]["reason_codes"]}
    assert decisions == {"APPROVE", "HOLD", "REJECT"}
    assert len(codes) >= 8
