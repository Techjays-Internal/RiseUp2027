from __future__ import annotations

from datetime import date

import pytest

from verdictiq.models import CaseBundle, Contract, Invoice, InvoiceLine, LedgerEntry, RateLine, Rule
from verdictiq.rules.normalize import company, lane_key, money, parse_date
from verdictiq.rules.templates import TEMPLATES, within_tolerance


# ---------------------------------------------------------------- factories

def make_contract(rate: float = 2000.0, **kw) -> Contract:
    data = dict(
        doc_id="C1", contract_number="CN-100", vendor="Oceanic Freight Pvt. Ltd.", buyer="Acme",
        effective_from=date(2026, 1, 1), effective_to=date(2026, 12, 31),
        rates=[RateLine(line_id="RL1", lane="CHENNAI-ROTTERDAM", service="40HC", rate=rate,
                        clause="Schedule A, clause 3.1")],
    )
    data.update(kw)
    return Contract(**data)


def make_line(rate: float = 2000.0, qty: float = 2, amount: float | None = None, **kw) -> InvoiceLine:
    data = dict(line_id="L1", lane="Chennai - Rotterdam", service="40 HC", quantity=qty, rate=rate,
                amount=round(qty * rate, 2) if amount is None else amount)
    data.update(kw)
    return InvoiceLine(**data)


def make_bundle(lines: list[InvoiceLine] | None = None, ledger: list[LedgerEntry] | None = None,
                **inv_kw) -> CaseBundle:
    lines = lines if lines is not None else [make_line()]
    tax = inv_kw.pop("tax", 0.0)
    data = dict(doc_id="INV1", invoice_number="INV-001", vendor="OCEANIC FREIGHT", buyer="Acme",
                invoice_date=date(2026, 6, 1), contract_number="CN-100", lines=lines, tax=tax,
                total=round(sum(l.amount for l in lines) + tax, 2))
    data.update(inv_kw)
    return CaseBundle(case_id="case1", invoice=Invoice(**data), ledger=ledger or [])


def rule(template: str, rid: str = "RX", **params) -> Rule:
    return Rule(id=rid, template=template, description=f"{template} test", source_text="x",
                params=params, investigable=(template == "compare"))


def run(r: Rule, bundle: CaseBundle, contract: Contract | None):
    return TEMPLATES[r.template].evaluate(r, bundle, contract)


# ---------------------------------------------------------------- normalize

def test_normalize_helpers():
    assert money("$1,234.50") == 1234.5
    assert money(3) == 3.0
    assert company("Oceanic Freight Pvt. Ltd.") == company("oceanic  freight") == "oceanic freight"
    assert company("Blue Corp, Inc.") == "blue"
    assert lane_key("Chennai - Rotterdam", "40 HC") == lane_key("CHENNAI-ROTTERDAM", "40HC")
    assert parse_date("2026-03-05") == date(2026, 3, 5)
    assert parse_date("05/03/2026") == date(2026, 3, 5)


def test_within_tolerance():
    assert within_tolerance(100, 100.9, abs_tol=1)
    assert not within_tolerance(100, 101.5, abs_tol=1)
    assert within_tolerance(100, 100.5, pct_tol=1)
    assert within_tolerance(100, 101.5, abs_tol=1, pct_tol=2)
    assert within_tolerance(100, 100)
    assert not within_tolerance(100, 100.02)


def test_templates_registry():
    assert set(TEMPLATES) >= {"compare", "tolerance", "calculation", "uniqueness", "date_window",
                              "must_exist", "cross_doc_match", "lookup", "data_quality"}
    assert TEMPLATES["tolerance"].evaluate(rule("tolerance"), make_bundle(), make_contract()) == []


# ---------------------------------------------------------------- compare

def test_compare_pass_exact():
    [res] = run(rule("compare", tolerance_pct=1.0), make_bundle(), make_contract())
    assert res.status == "pass" and res.line_id == "L1" and res.investigable
    assert res.expected == 2000.0 and res.actual == 2000.0 and res.difference == 0.0
    assert {e.doc_id for e in res.evidence} == {"C1", "INV1"}
    assert any(e.clause == "Schedule A, clause 3.1" for e in res.evidence)


def test_compare_half_percent_over_passes():
    b = make_bundle([make_line(rate=2010.0)])  # +0.5%
    [res] = run(rule("compare", tolerance_pct=1.0), b, make_contract())
    assert res.status == "pass"


def test_compare_five_percent_over_fails():
    b = make_bundle([make_line(rate=2100.0)])  # +5%
    [res] = run(rule("compare", tolerance_pct=1.0), b, make_contract())
    assert res.status == "fail"
    assert res.difference == 200.0


def test_compare_calculation_string():
    b = make_bundle([make_line(rate=2150.0, qty=2)])
    [res] = run(rule("compare", tolerance_pct=1.0), b, make_contract())
    assert res.status == "fail"
    assert res.calculation == ("billed 2150.00 vs contract 2000.00 (+7.50%, tolerance 1%) "
                               "x qty 2 = overcharge 300.00")
    assert res.difference == 300.0


def test_compare_unknown_lane_cannot_check():
    b = make_bundle([make_line(lane="MUMBAI-HAMBURG")])
    [res] = run(rule("compare", tolerance_pct=1.0), b, make_contract())
    assert res.status == "cannot_check" and res.line_id == "L1"


def test_compare_ignores_amendments():
    # Amendments are for the investigation step; compare uses base contract only.
    from verdictiq.models import Amendment
    b = make_bundle([make_line(rate=2200.0)])
    b.amendments = [Amendment(doc_id="A1", contract_number="CN-100", amendment_number="1",
                              effective_date=date(2026, 3, 1),
                              rates=[RateLine(line_id="RL1", lane="CHENNAI-ROTTERDAM", service="40HC",
                                              rate=2200.0, clause="Amendment 1")])]
    [res] = run(rule("compare", tolerance_pct=1.0), b, make_contract())
    assert res.status == "fail"


@pytest.mark.parametrize("template", ["compare", "date_window", "cross_doc_match", "data_quality"])
def test_cannot_check_without_contract(template):
    results = run(rule(template, tolerance_pct=1.0), make_bundle(), None)
    expected = "pass" if template == "data_quality" else "cannot_check"  # data_quality needs no contract
    assert len(results) == 1 and results[0].status == expected


# ---------------------------------------------------------------- calculation

def test_line_amount_pass_and_fail():
    ok = make_line(line_id="L1", rate=100, qty=3, amount=300.5)
    bad = make_line(line_id="L2", rate=100, qty=3, amount=330.0)
    res = run(rule("calculation", mode="line_amount", tolerance_abs=1.0), make_bundle([ok, bad]), None)
    assert [r.status for r in res] == ["pass", "fail"]
    assert res[1].expected == 300.0 and res[1].actual == 330.0 and res[1].difference == 30.0


def test_invoice_total_pass_and_fail():
    good = make_bundle(tax=50.0)
    [r1] = run(rule("calculation", mode="invoice_total", tolerance_abs=1.0), good, None)
    assert r1.status == "pass" and r1.expected == 4050.0
    bad = make_bundle(tax=50.0, total=4100.0)
    [r2] = run(rule("calculation", mode="invoice_total", tolerance_abs=1.0), bad, None)
    assert r2.status == "fail" and r2.difference == 50.0


# ---------------------------------------------------------------- uniqueness

def test_uniqueness_pass():
    b = make_bundle(ledger=[LedgerEntry(vendor="Oceanic Freight", invoice_number="INV-000",
                                        invoice_date=date(2026, 5, 1))])
    [res] = run(rule("uniqueness"), b, None)
    assert res.status == "pass"


def test_uniqueness_hit():
    b = make_bundle(ledger=[LedgerEntry(vendor="Oceanic Freight Ltd", invoice_number="inv001",
                                        invoice_date=date(2026, 5, 1))])
    [res] = run(rule("uniqueness"), b, None)
    assert res.status == "fail"
    assert any("2026-05-01" in e.text for e in res.evidence)


def test_uniqueness_other_vendor_ok():
    b = make_bundle(ledger=[LedgerEntry(vendor="Other Lines", invoice_number="INV-001",
                                        invoice_date=date(2026, 5, 1))])
    [res] = run(rule("uniqueness"), b, None)
    assert res.status == "pass"


# ---------------------------------------------------------------- date_window

def test_date_window_pass_on_boundary():
    [res] = run(rule("date_window"), make_bundle(invoice_date=date(2026, 12, 31)), make_contract())
    assert res.status == "pass"


def test_date_window_outside_fails():
    [res] = run(rule("date_window"), make_bundle(invoice_date=date(2027, 1, 15)), make_contract())
    assert res.status == "fail"


# ---------------------------------------------------------------- must_exist

def test_must_exist():
    r = rule("must_exist", field="contract_number")
    assert run(r, make_bundle(), None)[0].status == "pass"
    assert run(r, make_bundle(contract_number=None), None)[0].status == "fail"
    assert run(r, make_bundle(contract_number="  "), None)[0].status == "fail"


# ---------------------------------------------------------------- cross_doc_match

def test_cross_doc_match():
    r = rule("cross_doc_match", field="vendor")
    assert run(r, make_bundle(), make_contract())[0].status == "pass"
    assert run(r, make_bundle(vendor="Seaways GmbH"), make_contract())[0].status == "fail"


# ---------------------------------------------------------------- lookup

def test_lookup():
    assert run(rule("lookup"), make_bundle(), None) == []
    assert run(rule("lookup", allowed=["Oceanic Freight Inc"]), make_bundle(), None)[0].status == "pass"
    assert run(rule("lookup", allowed=["Other"]), make_bundle(), None)[0].status == "fail"


# ---------------------------------------------------------------- lane_key spellings

def test_lane_key_spellings():
    k = lane_key("Chennai - Rotterdam", "40HC")
    assert lane_key("CHENNAI→ROTTERDAM", "40HC") == k
    assert lane_key("chennai to rotterdam", "40HC") == k
    assert lane_key("Chennai – Rotterdam", "40HC") == lane_key("Chennai — Rotterdam", "40HC") == k
    assert lane_key("Chennai ⇒ Rotterdam", "40HC") == lane_key("Chennai ➔ Rotterdam", "40HC") == k
    assert lane_key("Chennai -> Rotterdam", "40HC") == lane_key("  chennai=>rotterdam ", "40HC") == k
    assert lane_key("Toronto - Toledo", "40HC") != lane_key("Ronto - Ledo", "40HC")


@pytest.mark.parametrize("a,b", [
    ("40' HC", "40HC"), ("40HQ", "40HC"), ("40' HQ", "40HC"), ("40'HC", "40HC"), ("40ft HC", "40HC"),
    ("40’ hc", "40HC"), ("20' Dry", "20GP"), ("20DV", "20GP"), ("20DC", "20GP"), ("20 STD", "20GP"),
    ("20'", "20GP"), ("20FT", "20GP"), ("40'", "40GP"), ("40 GP", "40GP"),
])
def test_lane_key_equipment_aliases(a, b):
    assert lane_key("X", a) == lane_key("X", b)


def test_lane_key_distinguishes_equipment():
    assert lane_key("X", "40HC") != lane_key("X", "40GP")
    assert lane_key("X", "20GP") != lane_key("X", "40GP")


# ---------------------------------------------------------------- compare rate_source=effective (R8)

def _amend(rate: float, number: str = "A1", day: date = date(2026, 3, 1), doc_id: str | None = None):
    from verdictiq.models import Amendment
    return Amendment(doc_id=doc_id or number, contract_number="CN-100", amendment_number=number,
                     effective_date=day,
                     rates=[RateLine(line_id="RL1", lane="CHENNAI-ROTTERDAM", service="40HC", rate=rate,
                                     clause="Schedule A, clause 3.1")])


R8 = dict(rate_source="effective", tolerance_pct=1.0)


def test_r8_catches_lowered_rate_billed_at_old_rate():
    b = make_bundle([make_line(rate=2000.0, qty=2)])
    b.amendments = [_amend(1810.0)]
    [res] = run(rule("compare", rid="R8", **R8), b, make_contract())
    assert res.status == "fail" and res.investigable
    assert res.expected == 1810.0 and res.actual == 2000.0 and res.difference == 380.0
    assert any(e.doc_id == "A1" and e.clause == "A1 / Schedule A, clause 3.1" for e in res.evidence)
    # R1 (base) does not see it
    [r1] = run(rule("compare", tolerance_pct=1.0), b, make_contract())
    assert r1.status == "pass"


def test_r8_pass_when_billed_amended_rate():
    b = make_bundle([make_line(rate=1810.0)])
    b.amendments = [_amend(1810.0)]
    [res] = run(rule("compare", **R8), b, make_contract())
    assert res.status == "pass" and res.difference == 0.0


def test_r8_no_amendment_defers_to_r1():
    b = make_bundle([make_line(rate=2500.0)])
    [res] = run(rule("compare", **R8), b, make_contract())
    assert res.status == "pass" and res.calculation == "no applicable amendment; covered by R1"


def test_r8_conflict_needs_review():
    b = make_bundle([make_line(rate=2000.0)])
    b.amendments = [_amend(1810.0, "A1"), _amend(1900.0, "A2")]
    [res] = run(rule("compare", **R8), b, make_contract())
    assert res.status == "needs_review"
    assert res.expected == [1810.0, 1900.0]
    assert {e.doc_id for e in res.evidence} >= {"A1", "A2"}


def test_r8_unknown_lane_cannot_check():
    b = make_bundle([make_line(lane="MUMBAI-HAMBURG")])
    [res] = run(rule("compare", **R8), b, make_contract())
    assert res.status == "cannot_check"


def test_compare_bad_rate_source():
    with pytest.raises(ValueError):
        run(rule("compare", rate_source="nope"), make_bundle(), make_contract())


def test_compare_currency_mismatch_needs_review():
    b = make_bundle(currency="eur")
    for params in ({"tolerance_pct": 1.0}, R8):
        [res] = run(rule("compare", **params), b, make_contract())
        assert res.status == "needs_review" and res.difference is None
    [ok] = run(rule("compare", tolerance_pct=1.0), make_bundle(currency="usd"), make_contract())
    assert ok.status == "pass"


# ---------------------------------------------------------------- cross_doc_match currency (R9)

def test_cross_doc_match_currency():
    r = rule("cross_doc_match", rid="R9", field="currency", on_fail="needs_review")
    assert run(r, make_bundle(currency="usd"), make_contract())[0].status == "pass"
    [res] = run(r, make_bundle(currency="EUR"), make_contract())
    assert res.status == "needs_review" and res.expected == "USD" and res.actual == "EUR"
    assert run(rule("cross_doc_match", field="currency"), make_bundle(currency="EUR"),
               make_contract())[0].status == "fail"


def test_cross_doc_match_bad_params():
    with pytest.raises(ValueError):
        run(rule("cross_doc_match", field="buyer_tax_id"), make_bundle(), make_contract())
    with pytest.raises(ValueError):
        run(rule("cross_doc_match", on_fail="ignore"), make_bundle(), make_contract())


# ---------------------------------------------------------------- data_quality (R10)

def _dq(bundle):
    return run(rule("data_quality", rid="R10"), bundle, None)


def test_data_quality_clean_passes():
    [res] = _dq(make_bundle())
    assert res.status == "pass" and not res.investigable


def test_data_quality_credit_line_passes():
    credit = make_line(line_id="L2", qty=-1, rate=2490.0, amount=-2490.0)
    [res] = _dq(make_bundle([make_line(), credit]))
    assert res.status == "pass"


def test_data_quality_no_lines():
    [res] = _dq(make_bundle([], total=0.0))
    assert res.status == "needs_review" and "no lines" in res.calculation


@pytest.mark.parametrize("field", ["rate", "quantity", "amount"])
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_data_quality_non_finite(field, bad):
    kw = {"rate": 100.0, "qty": 1, "amount": 100.0}
    kw[{"quantity": "qty"}.get(field, field)] = bad
    b = make_bundle([make_line(**kw)], total=0.0)
    res = _dq(b)
    assert [r.status for r in res] == ["needs_review"] and res[0].line_id == "L1"
    assert field in res[0].calculation


def test_data_quality_negative_rate():
    [res] = _dq(make_bundle([make_line(rate=-100.0, qty=1)]))
    assert res.status == "needs_review" and "negative rate" in res.calculation


def test_data_quality_duplicate_line_ids_and_multiple_problems():
    res = _dq(make_bundle([make_line(), make_line(rate=-5.0, qty=1)]))
    assert [r.status for r in res] == ["needs_review", "needs_review"]
    assert any("duplicate line_id L1" in r.calculation for r in res)
    assert any("negative rate" in r.calculation for r in res)
