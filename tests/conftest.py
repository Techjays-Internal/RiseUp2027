"""Shared fixtures. No test here calls a real model or writes to the committed data."""

from __future__ import annotations

import json

import pytest

from invoice_agent import config
from invoice_agent.config import Settings
from invoice_agent.datagen import build


@pytest.fixture(scope="session")
def cases() -> dict[str, dict]:
    """The committed eval cases, by case id."""
    lines = (config.EVALS_DIR / "cases.jsonl").read_text().splitlines()
    return {c["case_id"]: c for c in (json.loads(l) for l in lines if l.strip())}


@pytest.fixture(scope="session")
def heldout() -> dict[str, dict]:
    """The committed held-out cases, by case id."""
    lines = (config.EVALS_DIR / "heldout.jsonl").read_text().splitlines()
    return {c["case_id"]: c for c in (json.loads(l) for l in lines if l.strip())}


@pytest.fixture(scope="session")
def replay():
    """Rebuild the synthetic world in memory from the seed, exactly as `generate` does
    (dev cases only; `replay_all` adds the held-out ones)."""
    world, built = build()
    return world, {doc.case_id: doc for split, _, doc in built if split == "dev"}


@pytest.fixture(scope="session")
def replay_all():
    world, built = build()
    return world, built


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
