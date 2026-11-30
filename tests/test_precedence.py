from __future__ import annotations

from datetime import date

from verdictiq.models import Amendment, CaseBundle, Contract, Invoice, InvoiceLine, RateLine
from verdictiq.rules.precedence import EffectiveRate, effective_rate

AS_OF = date(2026, 6, 1)


def contract() -> Contract:
    return Contract(doc_id="C1", contract_number="CN-100", vendor="Oceanic", buyer="Acme",
                    effective_from=date(2026, 1, 1), effective_to=date(2026, 12, 31),
                    rates=[RateLine(line_id="RL1", lane="CHENNAI-ROTTERDAM", service="40HC", rate=2000.0,
                                    clause="Schedule A, clause 3.1")])


def amend(doc_id: str, number: str, day: date, rate: float, contract_number: str = "CN-100",
          lane: str = "CHENNAI-ROTTERDAM", service: str = "40HC") -> Amendment:
    return Amendment(doc_id=doc_id, contract_number=contract_number, amendment_number=number,
                     effective_date=day,
                     rates=[RateLine(line_id="RL1", lane=lane, service=service, rate=rate,
                                     clause="Schedule A, clause 3.1")])


def bundle(*amendments: Amendment) -> CaseBundle:
    line = InvoiceLine(line_id="L1", lane="CHENNAI-ROTTERDAM", service="40HC", quantity=1, rate=2000,
                       amount=2000)
    inv = Invoice(doc_id="INV1", invoice_number="I1", vendor="Oceanic", buyer="Acme", invoice_date=AS_OF,
                  contract_number="CN-100", lines=[line], total=2000)
    return CaseBundle(case_id="c", invoice=inv, contracts=[contract()], amendments=list(amendments))


def eff(b: CaseBundle, lane: str = "Chennai → Rotterdam", service: str = "40' HQ") -> EffectiveRate:
    return effective_rate(b, contract(), lane, service, AS_OF)


def test_base_when_no_amendment():
    e = eff(bundle())
    assert e.status == "base" and e.rate == 2000.0 and e.base_rate == 2000.0
    assert e.source_doc_id == "C1" and e.clause == "Schedule A, clause 3.1" and e.amendment_number is None


def test_amended():
    e = eff(bundle(amend("A1", "A1", date(2026, 3, 1), 1810.0)))
    assert e.status == "amended" and e.rate == 1810.0 and e.base_rate == 2000.0
    assert e.source_doc_id == "A1" and e.amendment_number == "A1"
    assert e.clause == "A1 / Schedule A, clause 3.1" and e.effective_date == date(2026, 3, 1)


def test_latest_wins():
    e = eff(bundle(amend("A2", "A2", date(2026, 4, 1), 2100.0), amend("A1", "A1", date(2026, 2, 1), 1810.0)))
    assert e.status == "amended" and e.rate == 2100.0 and e.amendment_number == "A2"
    assert e.superseded == ["A1"]


def test_future_ignored():
    e = eff(bundle(amend("A1", "A1", date(2026, 3, 1), 1810.0), amend("A2", "A2", date(2026, 7, 1), 2500.0)))
    assert e.status == "amended" and e.rate == 1810.0 and e.ignored_future == ["A2"]
    only_future = eff(bundle(amend("A2", "A2", date(2026, 7, 1), 2500.0)))
    assert only_future.status == "base" and only_future.rate == 2000.0 and only_future.ignored_future == ["A2"]


def test_effective_on_as_of_applies():
    e = eff(bundle(amend("A1", "A1", AS_OF, 1810.0)))
    assert e.status == "amended" and e.rate == 1810.0


def test_conflict_same_date():
    e = eff(bundle(amend("A1", "A1", date(2026, 3, 1), 1810.0), amend("A2", "A2", date(2026, 3, 1), 1900.0)))
    assert e.status == "conflict" and e.rate is None
    assert e.conflicting_rates == [1810.0, 1900.0] and sorted(e.conflicting_amendments) == ["A1", "A2"]


def test_same_date_same_rate_is_not_conflict():
    e = eff(bundle(amend("A1", "A1", date(2026, 3, 1), 1810.0), amend("A2", "A2", date(2026, 3, 1), 1810.0)))
    assert e.status == "amended" and e.rate == 1810.0


def test_not_found():
    e = eff(bundle(), lane="MUMBAI-HAMBURG", service="20GP")
    assert e.status == "not_found" and e.rate is None and e.base_rate is None


def test_amendment_adds_new_lane():
    b = bundle(amend("A1", "A1", date(2026, 3, 1), 1500.0, lane="MUMBAI-HAMBURG", service="20GP"))
    e = eff(b, lane="Mumbai to Hamburg", service="20' Dry")
    assert e.status == "amended" and e.rate == 1500.0 and e.base_rate is None


def test_other_contract_ignored():
    e = eff(bundle(amend("AX", "A1", date(2026, 3, 1), 1000.0, contract_number="CN-999")))
    assert e.status == "base" and e.rate == 2000.0


def test_other_lane_amendment_ignored():
    e = eff(bundle(amend("A1", "A1", date(2026, 3, 1), 999.0, lane="CHENNAI-HAMBURG")))
    assert e.status == "base"
