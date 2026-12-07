"""Shared fixtures. No test here calls a real model or writes to the committed data."""

from __future__ import annotations

import json
import random

import pytest

from invoice_agent import config
from invoice_agent.config import Settings
from invoice_agent.datagen import CASE_PLAN, SCENARIOS, SEED, World


@pytest.fixture(scope="session")
def cases() -> dict[str, dict]:
    """The committed eval cases, by case id."""
    lines = (config.EVALS_DIR / "cases.jsonl").read_text().splitlines()
    return {c["case_id"]: c for c in (json.loads(l) for l in lines if l.strip())}


@pytest.fixture(scope="session")
def replay():
    """Rebuild the synthetic world in memory from the seed, exactly as `generate` does."""
    world = World(random.Random(SEED))
    docs = {}
    for i, scenario in enumerate(CASE_PLAN, start=1):
        case_id = f"case-{i:03d}"
        docs[case_id] = SCENARIOS[scenario][0](world, case_id)
    return world, docs


@pytest.fixture
def settings() -> Settings:
    return Settings(base_url="http://fake.invalid/v1", api_key="test", model="fake-model",
                    max_steps=6, timeout_s=5)


def decision_args(doc, decision: str, codes: list[str], vendor_id, po_number) -> dict:
    """submit_decision arguments with the invoice's figures exactly as printed."""
    return {
        "lines": [{"sku": l.sku, "qty": l.qty, "unit_price": l.unit_price, "amount": l.amount}
                  for l in doc.lines],
        "subtotal": doc.subtotal,
        "tax": doc.tax,
        "invoice_total": doc.total,
        "decision": decision,
        "reason_codes": codes,
        "vendor_id": vendor_id,
        "po_number": po_number,
        "invoice_number": doc.invoice_number,
        "explanation": "test",
    }
