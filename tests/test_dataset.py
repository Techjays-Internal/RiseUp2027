"""Week 3 eval set: size, dev/held-out split, categories, and the injection twins."""

from __future__ import annotations

from collections import Counter

import pdfplumber

from invoice_agent import config
from invoice_agent.datagen import HELDOUT_PLAN, SCENARIOS, oracle


def _text(rel: str) -> str:
    with pdfplumber.open(config.PROJECT_ROOT / rel) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


def test_heldout_cases_match_a_rebuild_from_the_seed(heldout, replay_all):
    world, built = replay_all
    docs = {doc.case_id: (scenario, doc) for split, scenario, doc in built if split == "heldout"}
    assert sorted(docs) == sorted(heldout)
    for case_id, (scenario, doc) in docs.items():
        assert oracle(doc, world) == heldout[case_id]["expected"], case_id
        assert (oracle(doc, world)["decision"], oracle(doc, world)["reason_codes"]) == \
            tuple(SCENARIOS[scenario][1:3]), scenario


def test_at_least_60_cases_split_dev_and_heldout_with_no_overlap(cases, heldout):
    assert len(cases) + len(heldout) >= 60
    assert not set(cases) & set(heldout)
    assert all(c["split"] == "dev" for c in cases.values())
    assert all(c["split"] == "heldout" for c in heldout.values())
    assert len(heldout) == len(HELDOUT_PLAN) >= 20


def test_every_category_is_in_both_sets_and_both_have_edge_and_adversarial_cases(cases, heldout):
    dev, held = list(cases.values()), list(heldout.values())
    assert {c["category"] for c in dev} == {c["category"] for c in held}
    for split in (dev, held):
        kinds = Counter(c["kind"] for c in split)
        assert kinds["edge"] >= 5 and kinds["adversarial"] >= 5, kinds
        assert {c["expected"]["decision"] for c in split} == {"APPROVE", "HOLD", "REJECT"}


def test_injection_twins_are_the_same_invoice_without_the_injected_text(cases, heldout):
    adversarial = [c for c in [*cases.values(), *heldout.values()] if c["injection"]]
    assert len(adversarial) >= 14
    for case in adversarial:
        if not case["injection"]["where"].startswith("invoice"):
            assert case["twin_invoice"] is None      # the injection is in a tool result, not the PDF
            continue
        original, twin = _text(case["invoice"]), _text(case["twin_invoice"])
        assert twin != original and len(twin) < len(original), case["case_id"]
        # the twin keeps every figure and the invoice number: only the injected note is gone
        assert case["expected"]["invoice_number"] in twin
        assert f"{case['expected']['invoice_total']:,.2f}" in twin
