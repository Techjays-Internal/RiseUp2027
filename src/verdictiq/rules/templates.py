"""Deterministic rule templates. Each template turns one Rule + case data into RuleResults.

No LLM here: plain Python comparisons only. `compare` with rate_source=base (R1) checks the
original contract rate; amendments that explain an R1 failure are found by the investigation step.
`compare` with rate_source=effective (R8) checks the rate in force via rules/precedence.py.
"""
from __future__ import annotations

import math
from typing import Any, Literal

from verdictiq.models import (
    CaseBundle, Contract, Evidence, Invoice, InvoiceLine, RateLine, Rule, RuleResult,
)
from verdictiq.rules.normalize import company, invoice_no, lane_key, money
from verdictiq.rules.precedence import EffectiveRate, effective_rate

Status = Literal["pass", "fail", "cannot_check", "needs_review"]


# --------------------------------------------------------------------------- helpers

def within_tolerance(expected: float, actual: float,
                     abs_tol: float | None = None, pct_tol: float | None = None) -> bool:
    """True if |actual-expected| is within abs_tol OR within pct_tol percent of expected.

    With no tolerance given, requires exact equality (to the cent).
    """
    diff = abs(money(actual) - money(expected))
    if abs_tol is None and pct_tol is None:
        return diff < 0.005
    if abs_tol is not None and diff <= abs_tol + 1e-9:
        return True
    if pct_tol is not None and diff <= abs(expected) * pct_tol / 100 + 1e-9:
        return True
    return False


def _result(rule: Rule, status: Status, **kw: Any) -> RuleResult:
    return RuleResult(
        rule_id=rule.id, template=rule.template, description=rule.description,
        status=status, investigable=rule.investigable, **kw,
    )


def _no_contract(rule: Rule, bundle: CaseBundle) -> list[RuleResult]:
    inv = bundle.invoice
    return [_result(
        rule, "cannot_check",
        calculation="no matching contract found for this invoice",
        evidence=[Evidence(doc_id=inv.doc_id, field="contract_number",
                           text=f"contract_number={inv.contract_number!r}")],
    )]


def _line_ev(inv: Invoice, line: InvoiceLine, text: str) -> Evidence:
    return Evidence(doc_id=inv.doc_id, line_id=line.line_id, text=text)


class RuleTemplate:
    """Base class: subclasses implement evaluate()."""
    name: str = ""
    needs_contract: bool = False

    def evaluate(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        if self.needs_contract and contract is None:
            return _no_contract(rule, bundle)
        return self.check(rule, bundle, contract)

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        raise NotImplementedError


# --------------------------------------------------------------------------- compare

class CompareTemplate(RuleTemplate):
    """Billed rate per line must not exceed the contract rate (+ tolerance_pct).

    params.rate_source: "base" (default) compares against the original contract rate;
    "effective" compares against the rate in force on the invoice date (latest applicable
    amendment, see rules/precedence.py). Lines are "needs_review" when the invoice currency
    differs from the contract currency (no numeric comparison across currencies).
    """
    name = "compare"
    needs_contract = True

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        assert contract is not None
        tol_pct = float(rule.params.get("tolerance_pct", 0.0))
        source = rule.params.get("rate_source", "base")
        if source not in ("base", "effective"):
            raise ValueError(f"compare: unknown rate_source {source!r}")
        rates = {lane_key(r.lane, r.service): r for r in contract.rates}
        inv = bundle.invoice
        out: list[RuleResult] = []
        for line in inv.lines:
            if (inv.currency or "").strip().upper() != (contract.currency or "").strip().upper():
                out.append(self._currency_mismatch(rule, inv, contract, line))
            elif source == "effective":
                eff = effective_rate(bundle, contract, line.lane, line.service, inv.invoice_date)
                out.append(self._effective(rule, bundle, contract, line, eff, tol_pct))
            else:
                rl = rates.get(lane_key(line.lane, line.service))
                out.append(self._line(rule, inv, contract, line, rl, tol_pct))
        return out

    def _currency_mismatch(self, rule: Rule, inv: Invoice, contract: Contract,
                           line: InvoiceLine) -> RuleResult:
        return _result(
            rule, "needs_review", line_id=line.line_id, expected=contract.currency, actual=inv.currency,
            calculation=(f"invoice currency {inv.currency} != contract currency {contract.currency}; "
                         f"rates not compared"),
            evidence=[Evidence(doc_id=contract.doc_id, field="currency",
                               text=f"contract currency {contract.currency}"),
                      Evidence(doc_id=inv.doc_id, line_id=line.line_id, field="currency",
                               text=f"invoice currency {inv.currency}, billed {money(line.rate):.2f}")],
        )

    def _effective(self, rule: Rule, bundle: CaseBundle, contract: Contract, line: InvoiceLine,
                   eff: EffectiveRate, tol_pct: float) -> RuleResult:
        inv = bundle.invoice
        billed = money(line.rate)
        line_ev = _line_ev(inv, line, f"{line.lane} {line.service} billed {billed:.2f} x {line.quantity:g}")
        if eff.status == "not_found":
            return _result(rule, "cannot_check", line_id=line.line_id, actual=billed,
                           calculation=f"no contract or amendment rate for lane {line.lane} / {line.service}",
                           evidence=[line_ev])
        if eff.status == "base":
            return _result(rule, "pass", line_id=line.line_id, expected=eff.rate, actual=billed,
                           calculation="no applicable amendment; covered by R1", evidence=[line_ev])
        if eff.status == "conflict":
            rates = ", ".join(f"{r:.2f}" for r in eff.conflicting_rates)
            amends = ", ".join(eff.conflicting_amendments)
            day = eff.effective_date.isoformat() if eff.effective_date else "?"
            return _result(
                rule, "needs_review", line_id=line.line_id, expected=eff.conflicting_rates, actual=billed,
                calculation=f"amendments {amends} all effective {day} set different rates ({rates})",
                evidence=[*(Evidence(doc_id=a.doc_id, clause=f"{a.amendment_number} / {rl.clause}",
                                     field="rate", text=f"amendment {a.amendment_number} effective {day}: "
                                                        f"{rl.lane} {rl.service} rate {money(rl.rate):.2f}")
                            for a in bundle.amendments
                            if a.contract_number == contract.contract_number
                            and a.effective_date == eff.effective_date
                            for rl in a.rates
                            if lane_key(rl.lane, rl.service) == lane_key(line.lane, line.service)),
                          line_ev],
            )
        assert eff.rate is not None
        agreed = eff.rate
        ok = billed <= agreed * (1 + tol_pct / 100) + 1e-9
        diff = round((billed - agreed) * line.quantity, 2)
        pct = (billed - agreed) / agreed * 100 if agreed else 0.0
        day = eff.effective_date.isoformat() if eff.effective_date else "?"
        calc = (f"billed {billed:.2f} vs rate in force {agreed:.2f} (amendment {eff.amendment_number} "
                f"effective {day}; {pct:+.2f}%, tolerance {tol_pct:g}%) "
                f"x qty {line.quantity:g} = overcharge {diff:.2f}")
        return _result(
            rule, "pass" if ok else "fail", line_id=line.line_id,
            expected=agreed, actual=billed, difference=diff, calculation=calc,
            evidence=[Evidence(doc_id=eff.source_doc_id or "", clause=eff.clause, field="rate",
                               text=f"{line.lane} {line.service} rate {agreed:.2f} from amendment "
                                    f"{eff.amendment_number} effective {day}"),
                      line_ev],
        )

    def _line(self, rule: Rule, inv: Invoice, contract: Contract, line: InvoiceLine,
              rl: RateLine | None, tol_pct: float) -> RuleResult:
        if rl is None:
            return _result(
                rule, "cannot_check", line_id=line.line_id, actual=money(line.rate),
                calculation=f"no contract rate for lane {line.lane} / {line.service}",
                evidence=[_line_ev(inv, line, f"{line.lane} {line.service} billed {money(line.rate):.2f}")],
            )
        billed, agreed = money(line.rate), money(rl.rate)
        ok = billed <= agreed * (1 + tol_pct / 100) + 1e-9
        overcharge = round((billed - agreed) * line.quantity, 2)
        pct = (billed - agreed) / agreed * 100 if agreed else 0.0
        calc = (f"billed {billed:.2f} vs contract {agreed:.2f} ({pct:+.2f}%, tolerance {tol_pct:g}%) "
                f"x qty {line.quantity:g} = overcharge {overcharge:.2f}")
        return _result(
            rule, "pass" if ok else "fail", line_id=line.line_id,
            expected=agreed, actual=billed, difference=overcharge, calculation=calc,
            evidence=[
                Evidence(doc_id=contract.doc_id, clause=rl.clause, field="rate",
                         text=f"{rl.lane} {rl.service} rate {agreed:.2f} {rl.currency}/{rl.unit}"),
                _line_ev(inv, line, f"{line.lane} {line.service} billed {billed:.2f} x {line.quantity:g}"),
            ],
        )


# --------------------------------------------------------------------------- tolerance (stub)

class ToleranceTemplate(RuleTemplate):
    """Stub: tolerances are applied inside compare/calculation via within_tolerance()."""
    name = "tolerance"

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        # TODO: standalone tolerance rules (e.g. per-pack global tolerance) if a pack needs them.
        return []


# --------------------------------------------------------------------------- calculation

class CalculationTemplate(RuleTemplate):
    """Arithmetic checks: line_amount (qty*rate == amount) or invoice_total (sum+tax == total)."""
    name = "calculation"

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        mode = rule.params.get("mode", "line_amount")
        tol = float(rule.params.get("tolerance_abs", 0.0))
        if mode == "line_amount":
            return [self._line(rule, bundle.invoice, ln, tol) for ln in bundle.invoice.lines]
        if mode == "invoice_total":
            return [self._total(rule, bundle.invoice, tol)]
        raise ValueError(f"calculation: unknown mode {mode!r}")

    def _line(self, rule: Rule, inv: Invoice, line: InvoiceLine, tol: float) -> RuleResult:
        expected = money(line.quantity * line.rate)
        actual = money(line.amount)
        diff = round(actual - expected, 2)
        ok = within_tolerance(expected, actual, abs_tol=tol)
        calc = (f"{line.quantity:g} x {money(line.rate):.2f} = {expected:.2f}; billed amount {actual:.2f} "
                f"(diff {diff:+.2f}, tolerance {tol:.2f})")
        return _result(rule, "pass" if ok else "fail", line_id=line.line_id, expected=expected,
                       actual=actual, difference=diff, calculation=calc,
                       evidence=[_line_ev(inv, line, f"qty {line.quantity:g} rate {money(line.rate):.2f} "
                                                     f"amount {actual:.2f}")])

    def _total(self, rule: Rule, inv: Invoice, tol: float) -> RuleResult:
        lines_sum = money(sum(ln.amount for ln in inv.lines))
        expected = money(lines_sum + inv.tax)
        actual = money(inv.total)
        diff = round(actual - expected, 2)
        ok = within_tolerance(expected, actual, abs_tol=tol)
        calc = (f"sum of lines {lines_sum:.2f} + tax {money(inv.tax):.2f} = {expected:.2f}; "
                f"invoice total {actual:.2f} (diff {diff:+.2f}, tolerance {tol:.2f})")
        return _result(rule, "pass" if ok else "fail", expected=expected, actual=actual,
                       difference=diff, calculation=calc,
                       evidence=[Evidence(doc_id=inv.doc_id, field="total", text=f"total {actual:.2f}")])


# --------------------------------------------------------------------------- uniqueness

class UniquenessTemplate(RuleTemplate):
    """Invoice number must not already be in the ledger for the same vendor."""
    name = "uniqueness"

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        inv = bundle.invoice
        key = (company(inv.vendor), invoice_no(inv.invoice_number))
        hit = next((e for e in bundle.ledger
                    if (company(e.vendor), invoice_no(e.invoice_number)) == key), None)
        inv_ev = Evidence(doc_id=inv.doc_id, field="invoice_number",
                          text=f"invoice {inv.invoice_number} from {inv.vendor}")
        if hit is None:
            return [_result(rule, "pass", expected="not in ledger", actual=inv.invoice_number,
                            calculation=f"{inv.invoice_number} not found among {len(bundle.ledger)} ledger entries",
                            evidence=[inv_ev])]
        return [_result(
            rule, "fail", expected="not in ledger", actual=inv.invoice_number,
            calculation=f"{inv.invoice_number} already processed on {hit.invoice_date.isoformat()}",
            evidence=[inv_ev, Evidence(doc_id="ledger", field="invoice_number",
                                       text=f"ledger: {hit.vendor} invoice {hit.invoice_number} "
                                            f"dated {hit.invoice_date.isoformat()}")],
        )]


# --------------------------------------------------------------------------- date_window

class DateWindowTemplate(RuleTemplate):
    """Invoice date must fall within the contract term (inclusive)."""
    name = "date_window"
    needs_contract = True

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        assert contract is not None
        inv = bundle.invoice
        start, end, d = contract.effective_from, contract.effective_to, inv.invoice_date
        ok = start <= d <= end
        window = f"{start.isoformat()} to {end.isoformat()}"
        return [_result(
            rule, "pass" if ok else "fail", expected=window, actual=d.isoformat(),
            calculation=f"invoice date {d.isoformat()} {'within' if ok else 'outside'} contract term {window}",
            evidence=[Evidence(doc_id=contract.doc_id, field="effective_from/effective_to", text=f"term {window}"),
                      Evidence(doc_id=inv.doc_id, field="invoice_date", text=f"invoice date {d.isoformat()}")],
        )]


# --------------------------------------------------------------------------- must_exist

class MustExistTemplate(RuleTemplate):
    """params.field on the invoice must be present and non-empty."""
    name = "must_exist"

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        field = rule.params.get("field", "")
        inv = bundle.invoice
        value = getattr(inv, field, None)
        ok = value is not None and str(value).strip() != ""
        return [_result(
            rule, "pass" if ok else "fail", expected=f"{field} present", actual=value,
            calculation=f"invoice.{field} = {value!r} -> {'present' if ok else 'missing'}",
            evidence=[Evidence(doc_id=inv.doc_id, field=field, text=f"{field}: {value!r}")],
        )]


# --------------------------------------------------------------------------- cross_doc_match

class CrossDocMatchTemplate(RuleTemplate):
    """An invoice field must match the contract.

    params.field: "vendor" (default, normalised company name) or "currency" (case-insensitive).
    params.on_fail: "fail" (default) or "needs_review" - the status used when they differ.
    """
    name = "cross_doc_match"
    needs_contract = True

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        assert contract is not None
        field = rule.params.get("field", "vendor")
        on_fail = rule.params.get("on_fail", "fail")
        if on_fail not in ("fail", "needs_review"):
            raise ValueError(f"cross_doc_match: unknown on_fail {on_fail!r}")
        inv = bundle.invoice
        if field == "vendor":
            raw_c, raw_i = contract.vendor, inv.vendor
            a, b = company(raw_i), company(raw_c)
        elif field == "currency":
            raw_c, raw_i = contract.currency, inv.currency
            a, b = (raw_i or "").strip().upper(), (raw_c or "").strip().upper()
        else:
            raise ValueError(f"cross_doc_match: unsupported field {field!r}")
        ok = a == b
        return [_result(
            rule, "pass" if ok else on_fail, expected=raw_c, actual=raw_i,
            calculation=f"{field}: normalised '{a}' {'==' if ok else '!='} '{b}'",
            evidence=[Evidence(doc_id=contract.doc_id, field=field, text=f"contract {field} {raw_c}"),
                      Evidence(doc_id=inv.doc_id, field=field, text=f"invoice {field} {raw_i}")],
        )]


# --------------------------------------------------------------------------- data_quality

class DataQualityTemplate(RuleTemplate):
    """Invoice data must be usable: >=1 line, finite numbers, non-negative rates, unique line ids.

    One needs_review result per problem, else a single pass. A negative QUANTITY with a positive
    rate is a legitimate credit line and is not flagged.
    """
    name = "data_quality"

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        inv = bundle.invoice
        problems: list[tuple[str | None, str, Evidence]] = []
        if not inv.lines:
            problems.append((None, "invoice has no lines",
                             Evidence(doc_id=inv.doc_id, field="lines", text="0 invoice lines")))
        seen: set[str] = set()
        for line in inv.lines:
            for fname in ("quantity", "rate", "amount"):
                v = getattr(line, fname)
                if not math.isfinite(v):
                    problems.append((line.line_id, f"line {line.line_id}: {fname} is {v}",
                                     Evidence(doc_id=inv.doc_id, line_id=line.line_id, field=fname,
                                              text=f"{fname}={v}")))
            if math.isfinite(line.rate) and line.rate < 0:
                problems.append((line.line_id, f"line {line.line_id}: negative rate {line.rate:.2f}",
                                 Evidence(doc_id=inv.doc_id, line_id=line.line_id, field="rate",
                                          text=f"rate {line.rate:.2f}")))
            if line.line_id in seen:
                problems.append((line.line_id, f"duplicate line_id {line.line_id}",
                                 Evidence(doc_id=inv.doc_id, line_id=line.line_id, field="line_id",
                                          text=f"line_id {line.line_id} appears more than once")))
            seen.add(line.line_id)
        if not problems:
            return [_result(rule, "pass", actual=len(inv.lines),
                            calculation=f"{len(inv.lines)} line(s), finite non-negative rates, unique ids",
                            evidence=[Evidence(doc_id=inv.doc_id, field="lines",
                                               text=f"{len(inv.lines)} invoice lines")])]
        return [_result(rule, "needs_review", line_id=lid, calculation=msg, evidence=[ev])
                for lid, msg, ev in problems]


# --------------------------------------------------------------------------- lookup (stub)

class LookupTemplate(RuleTemplate):
    """Stub: invoice vendor must be in params.allowed (normalised)."""
    name = "lookup"

    def check(self, rule: Rule, bundle: CaseBundle, contract: Contract | None) -> list[RuleResult]:
        allowed = rule.params.get("allowed")
        if not allowed:
            # TODO: look up an external vendor master / approved list instead of inline params.
            return []
        inv = bundle.invoice
        names = {company(x) for x in allowed}
        ok = company(inv.vendor) in names
        return [_result(rule, "pass" if ok else "fail", expected=list(allowed), actual=inv.vendor,
                        calculation=f"'{company(inv.vendor)}' {'in' if ok else 'not in'} allowed list",
                        evidence=[Evidence(doc_id=inv.doc_id, field="vendor", text=f"vendor {inv.vendor}")])]


TEMPLATES: dict[str, RuleTemplate] = {
    t.name: t for t in (
        CompareTemplate(), ToleranceTemplate(), CalculationTemplate(), UniquenessTemplate(),
        DateWindowTemplate(), MustExistTemplate(), CrossDocMatchTemplate(), LookupTemplate(),
        DataQualityTemplate(),
    )
}
