from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from verdictiq.models import CaseBundle, Contract, Invoice, InvoiceLine, LedgerEntry, RateLine, Rule
from verdictiq.rules.engine import PACKS_DIR, Pack, failed, load_pack, load_pack_by_id, run_rules


def make_contract() -> Contract:
    return Contract(
        doc_id="C1", contract_number="CN-100", vendor="Oceanic Freight Pvt Ltd", buyer="Acme",
        effective_from=date(2026, 1, 1), effective_to=date(2026, 12, 31),
        rates=[RateLine(line_id="RL1", lane="CHENNAI-ROTTERDAM", service="40HC", rate=2000.0,
                        clause="Schedule A, clause 3.1"),
               RateLine(line_id="RL2", lane="CHENNAI-HAMBURG", service="20GP", rate=1200.0,
                        clause="Schedule A, clause 3.2")],
    )


def make_bundle(rate1: float = 2000.0) -> CaseBundle:
    lines = [
        InvoiceLine(line_id="L1", lane="CHENNAI-ROTTERDAM", service="40HC", quantity=2, rate=rate1,
                    amount=2 * rate1),
        InvoiceLine(line_id="L2", lane="CHENNAI-HAMBURG", service="20GP", quantity=1, rate=1200.0,
                    amount=1200.0),
    ]
    total = sum(l.amount for l in lines) + 100.0
    inv = Invoice(doc_id="INV1", invoice_number="INV-001", vendor="Oceanic Freight", buyer="Acme",
                  invoice_date=date(2026, 6, 1), contract_number="CN-100", lines=lines, tax=100.0,
                  total=total)
    ledger = [LedgerEntry(vendor="Oceanic Freight", invoice_number="INV-000", invoice_date=date(2026, 5, 1))]
    return CaseBundle(case_id="clean", invoice=inv, contracts=[make_contract()], ledger=ledger)


def test_packs_dir_points_at_repo_packs():
    assert PACKS_DIR.name == "packs"
    assert (PACKS_DIR / "freight_ratecard" / "rules.yaml").exists()


def test_load_freight_pack():
    pack = load_pack_by_id("freight_ratecard")
    assert isinstance(pack, Pack)
    assert pack.pack_id == "freight_ratecard"
    assert [r.id for r in pack.rules] == ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"]
    assert len(pack.rules) == 10
    r8 = next(r for r in pack.rules if r.id == "R8")
    assert r8.params == {"rate_source": "effective", "tolerance_pct": 1.0} and r8.investigable
    r10 = next(r for r in pack.rules if r.id == "R10")
    assert r10.template == "data_quality" and not r10.investigable
    r1 = pack.rules[0]
    assert r1.template == "compare" and r1.params["tolerance_pct"] == 1.0 and r1.investigable
    assert pack.precedence["amendment_order"] == "latest_effective_date_wins"
    assert pack.precedence["same_date_conflict"] == "needs_review"
    assert "amendment" in pack.rules_md.lower()
    assert load_pack(PACKS_DIR / "freight_ratecard").pack_id == "freight_ratecard"


def test_run_clean_bundle_all_pass():
    pack = load_pack_by_id("freight_ratecard")
    results = run_rules(pack, make_bundle(), make_contract())
    assert results, "expected results"
    assert all(r.status == "pass" for r in results), [(r.rule_id, r.status, r.calculation) for r in results]
    assert {r.rule_id for r in results} == {"R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10"}
    assert failed(results) == []


def test_run_overcharge_fails_r1():
    pack = load_pack_by_id("freight_ratecard")
    results = run_rules(pack, make_bundle(rate1=2150.0), make_contract())
    bad = failed(results)
    assert [r.rule_id for r in bad] == ["R1"]
    assert bad[0].line_id == "L1" and bad[0].difference == 300.0 and bad[0].investigable


def test_run_without_contract():
    pack = load_pack_by_id("freight_ratecard")
    results = run_rules(pack, make_bundle(), None)
    cc = {r.rule_id for r in results if r.status == "cannot_check"}
    assert cc == {"R1", "R5", "R7", "R8", "R9"}


def test_unknown_template_raises():
    pack = Pack(pack_id="x", name="x", rules=[Rule(id="Z", template="nope", description="d", source_text="s")])
    with pytest.raises(ValueError):
        run_rules(pack, make_bundle(), make_contract())


def test_disabled_rule_skipped():
    pack = Pack(pack_id="x", name="x",
                rules=[Rule(id="Z", template="nope", description="d", source_text="s", enabled=False)])
    assert run_rules(pack, make_bundle(), make_contract()) == []


def test_load_pack_missing(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        load_pack(tmp_path)


def test_amendment_lowering_rate_fails_r8_not_r1():
    from verdictiq.models import Amendment
    pack = load_pack_by_id("freight_ratecard")
    bundle = make_bundle()  # billed 2000 = base rate
    bundle.amendments = [Amendment(doc_id="A1", contract_number="CN-100", amendment_number="A1",
                                   effective_date=date(2026, 3, 1),
                                   rates=[RateLine(line_id="RL1", lane="CHENNAI-ROTTERDAM", service="40HC",
                                                   rate=1810.0, clause="Schedule A, clause 3.1")])]
    bad = failed(run_rules(pack, bundle, make_contract()))
    assert [(r.rule_id, r.line_id, r.difference) for r in bad] == [("R8", "L1", 380.0)]


def test_currency_mismatch_needs_review():
    pack = load_pack_by_id("freight_ratecard")
    bundle = make_bundle()
    bundle.invoice.currency = "EUR"
    results = run_rules(pack, bundle, make_contract())
    review = {r.rule_id for r in results if r.status == "needs_review"}
    assert review == {"R1", "R8", "R9"}
    assert failed(results) == []
