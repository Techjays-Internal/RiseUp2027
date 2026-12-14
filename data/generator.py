"""Seeded synthetic case generator for VerdictIQ (fictional parties only).

Writes data/cases/freight/case_01..case_15 as extracted-facts JSON (see
verdictiq.adapters.facts_json). Every number is derived from random.Random(seed);
Faker (seeded) is used only for incidental text.

    python -m data.generator --seed 42
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
from datetime import date
from pathlib import Path

from faker import Faker

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from verdictiq.models import (  # noqa: E402
    Amendment,
    Contract,
    CreditNote,
    Expected,
    Invoice,
    InvoiceLine,
    LedgerEntry,
    RateLine,
    Verdict,
)

VENDOR = "Northwind Freight Ltd"
BUYER = "Contoso Retail"
OTHER_VENDOR = "Fabrikam Shipping"
CONTRACT_NO = "NWF-2026-001"
LANES = ["CHENNAI-ROTTERDAM", "NHAVA SHEVA-HAMBURG", "CHENNAI-SINGAPORE"]
SERVICES = ["20GP", "40GP", "40HC"]
SERVICE_FACTOR = {"20GP": 1.0, "40GP": 1.55, "40HC": 1.7}
LANE_BASE = {"CHENNAI-ROTTERDAM": (1350, 1900), "NHAVA SHEVA-HAMBURG": (1250, 1800), "CHENNAI-SINGAPORE": (800, 1050)}
PACK_DIRS = {"freight_ratecard": REPO_ROOT / "data" / "cases" / "freight"}


def r2(x: float) -> float:
    return round(x + 1e-9, 2)


def _write(path: Path, obj) -> None:
    if isinstance(obj, list):
        data = [o.model_dump(mode="json") for o in obj]
    else:
        data = obj.model_dump(mode="json")
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def _contract(rng: random.Random) -> Contract:
    rates: list[RateLine] = []
    n = 0
    for lane in LANES:
        lo, hi = LANE_BASE[lane]
        base20 = rng.randint(lo, hi)
        for svc in SERVICES:
            n += 1
            rate = float(min(3500, round(base20 * SERVICE_FACTOR[svc] / 5) * 5))
            rates.append(RateLine(line_id=f"R{n}", lane=lane, service=svc, rate=rate,
                                  clause=f"Schedule A, clause 3.{n}", page=2))
    return Contract(doc_id=f"CON-{CONTRACT_NO}", contract_number=CONTRACT_NO, vendor=VENDOR, buyer=BUYER,
                    effective_from=date(2026, 1, 1), effective_to=date(2026, 12, 31), rates=rates)


def _rand_date(rng: random.Random, m_lo: int = 3, m_hi: int = 10) -> date:
    return date(2026, rng.randint(m_lo, m_hi), rng.randint(1, 28))


def _base_lines(rng: random.Random, contract: Contract, n_min: int = 1) -> list[InvoiceLine]:
    picks = rng.sample(contract.rates, rng.randint(n_min, 3))
    lines = []
    for i, rl in enumerate(picks, 1):
        qty = rng.randint(1, 4)
        lines.append(InvoiceLine(line_id=f"L{i}", lane=rl.lane, service=rl.service, quantity=float(qty),
                                 rate=rl.rate, amount=r2(qty * rl.rate),
                                 description=f"Ocean freight {rl.lane} {rl.service} x{qty}"))
    return lines


def _set_rate(line: InvoiceLine, rate: float) -> None:
    line.rate = r2(rate)
    line.amount = r2(line.quantity * line.rate)


def _totals(lines: list[InvoiceLine]) -> tuple[float, float]:
    s = r2(sum(l.amount for l in lines))
    tax = r2(s * 0.05)
    return tax, r2(s + tax)


def _base_of(contract: Contract, line: InvoiceLine) -> float:
    return next(r.rate for r in contract.rates if r.lane == line.lane and r.service == line.service)


def _ledger(rng: random.Random, inv_date: date, vendor: str, prefix: str) -> list[LedgerEntry]:
    entries = []
    for _ in range(rng.randint(2, 3)):
        d = date(2026, rng.randint(1, 2), rng.randint(1, 28))
        entries.append(LedgerEntry(vendor=vendor, invoice_number=f"{prefix}-{rng.randint(1000, 4999)}",
                                   invoice_date=d))
    entries.sort(key=lambda e: (e.invoice_date, e.invoice_number))
    return entries


def _build_case(case_no: int, contract: Contract, seed: int, fake: Faker) -> dict:
    rng = random.Random(seed * 1000 + case_no)
    files: dict[str, object] = {"contract.json": contract}
    amendments: list[Amendment] = []
    credit_notes: list[CreditNote] = []
    vendor, contract_no, prefix = VENDOR, CONTRACT_NO, "NWF-INV"
    inv_date = _rand_date(rng)
    lines = _base_lines(rng, contract, n_min=2 if case_no in (13,) else 1)
    inv_number = f"{prefix}-{rng.randint(5000, 9999)}"
    total_adjust = 0.0
    ledger_extra: list[LedgerEntry] = []
    verdict, failed, overcharge = Verdict.PASS, [], 0.0
    cause = "Clean invoice: all lines billed at contract rates; arithmetic, dates and parties consistent."

    if case_no in (4, 5):
        ln = lines[rng.randrange(len(lines))]
        base = ln.rate
        _set_rate(ln, base * (1 + rng.uniform(0.06, 0.10)))
        overcharge = r2((ln.rate - base) * ln.quantity)
        verdict, failed = Verdict.MISMATCH, ["R1"]
        cause = (f"Line {ln.line_id} ({ln.lane} {ln.service}) billed {ln.rate:.2f} vs contract {base:.2f} "
                 f"({(ln.rate / base - 1) * 100:.1f}% over); no amendment or credit note explains it.")
    elif case_no == 6:
        ln = lines[0]
        base = ln.rate
        _set_rate(ln, base * 1.005)
        cause = (f"Line {ln.line_id} billed {ln.rate:.2f} vs contract {base:.2f} (+0.5%), within the 1% "
                 f"tolerance; PASS.")
    elif case_no == 7:
        ln = lines[rng.randrange(len(lines))]
        ln.amount = r2(ln.amount + rng.randint(50, 300))
        verdict, failed = Verdict.MISMATCH, ["R2"]
        cause = (f"Line {ln.line_id} amount {ln.amount:.2f} != quantity {ln.quantity:g} x rate {ln.rate:.2f} "
                 f"= {ln.quantity * ln.rate:.2f}; extension error.")
    elif case_no == 8:
        total_adjust = float(rng.randint(100, 500))
        verdict, failed = Verdict.MISMATCH, ["R3"]
        cause = f"Invoice total overstated by {total_adjust:.2f} versus sum of lines plus tax."
    elif case_no == 9:
        ledger_extra = [LedgerEntry(vendor=vendor, invoice_number=inv_number,
                                    invoice_date=date(2026, 2, rng.randint(1, 28)))]
        verdict, failed = Verdict.MISMATCH, ["R4"]
        cause = f"Invoice number {inv_number} was already processed for {vendor} (duplicate submission)."
    elif case_no == 10:
        inv_date = date(2027, 2, 10)
        verdict, failed = Verdict.MISMATCH, ["R5"]
        cause = "Invoice dated 2027-02-10 falls outside contract term 2026-01-01..2026-12-31."
    elif case_no == 11:
        vendor, contract_no, prefix = OTHER_VENDOR, "FAB-2026-009", "FAB-INV"
        inv_number = f"{prefix}-{rng.randint(5000, 9999)}"
        verdict, failed = Verdict.CANNOT_CHECK, []
        cause = ("Invoice from Fabrikam Shipping references contract FAB-2026-009, which is not on file "
                 "(only the Northwind contract is available); cannot check rates.")
    elif case_no == 12:
        inv_date = _rand_date(rng, 4, 10)
        ln = lines[rng.randrange(len(lines))]
        base = ln.rate
        new = r2(round(base * (1 + rng.uniform(0.05, 0.09)) / 5) * 5)
        amendments.append(Amendment(
            doc_id=f"AMD-{CONTRACT_NO}-A1", contract_number=CONTRACT_NO, amendment_number="A1",
            effective_date=date(2026, 3, 1), note=fake.sentence(nb_words=10),
            rates=[RateLine(line_id="A1-1", lane=ln.lane, service=ln.service, rate=new,
                            clause="Amendment A1, clause 2.1")]))
        _set_rate(ln, new)
        verdict, failed = Verdict.PASS_EXPLAINED, ["R1"]
        cause = (f"Line {ln.line_id} billed {new:.2f} above base {base:.2f}, explained by amendment A1 "
                 f"(effective 2026-03-01) which set {ln.lane} {ln.service} to {new:.2f}.")
    elif case_no == 13:
        inv_date = date(2026, 6, 15)
        ln = lines[rng.randrange(len(lines))]
        base = ln.rate
        x1 = r2(round(base * 1.12 / 5) * 5)
        x2 = r2(round(base * 1.06 / 5) * 5)
        for no, eff, rate in (("A1", date(2026, 2, 1), x1), ("A2", date(2026, 5, 1), x2)):
            amendments.append(Amendment(
                doc_id=f"AMD-{CONTRACT_NO}-{no}", contract_number=CONTRACT_NO, amendment_number=no,
                effective_date=eff, note=fake.sentence(nb_words=10),
                rates=[RateLine(line_id=f"{no}-1", lane=ln.lane, service=ln.service, rate=rate,
                                clause=f"Amendment {no}, clause 2.1")]))
        _set_rate(ln, x2)
        verdict, failed = Verdict.PASS_EXPLAINED, ["R1"]
        cause = (f"Line {ln.line_id} billed {x2:.2f} (base {base:.2f}). A1 (2026-02-01, {x1:.2f}) is stale; "
                 f"A2 (2026-05-01, {x2:.2f}) is the latest amendment effective before 2026-06-15 and matches.")
    elif case_no == 14:
        ln = lines[rng.randrange(len(lines))]
        base = ln.rate
        _set_rate(ln, base * (1 + rng.uniform(0.05, 0.09)))
        credit = r2((ln.rate - base) * ln.quantity)
        credit_notes.append(CreditNote(
            doc_id="CN-NWF-0001", credit_note_number="NWF-CN-0001", vendor=VENDOR, contract_number=CONTRACT_NO,
            invoice_number=inv_number, line_id=ln.line_id, amount=credit,
            reason=f"Rate correction to contract rate for {ln.lane} {ln.service}",
            issue_date=date.fromordinal(inv_date.toordinal() + rng.randint(3, 10))))
        verdict, failed = Verdict.PASS_EXPLAINED, ["R1"]
        cause = (f"Line {ln.line_id} overbilled by {credit:.2f} ({ln.rate:.2f} vs {base:.2f} x {ln.quantity:g}); "
                 f"credit note NWF-CN-0001 credits exactly that amount.")
    elif case_no == 15:
        inv_date = _rand_date(rng, 5, 10)
        ln = lines[rng.randrange(len(lines))]
        base = ln.rate
        xa = r2(round(base * 1.08 / 5) * 5)
        xb = r2(round(base * 1.05 / 5) * 5)
        for no, rate in (("A1", xa), ("A2", xb)):
            amendments.append(Amendment(
                doc_id=f"AMD-{CONTRACT_NO}-{no}", contract_number=CONTRACT_NO, amendment_number=no,
                effective_date=date(2026, 4, 1), note=fake.sentence(nb_words=10),
                rates=[RateLine(line_id=f"{no}-1", lane=ln.lane, service=ln.service, rate=rate,
                                clause=f"Amendment {no}, clause 2.1")]))
        _set_rate(ln, xa)
        verdict, failed = Verdict.NEEDS_REVIEW, ["R1", "R8"]
        cause = (f"Amendments A1 ({xa:.2f}) and A2 ({xb:.2f}) are both effective 2026-04-01 for {ln.lane} "
                 f"{ln.service}; conflicting rates, invoice billed {xa:.2f} vs base {base:.2f}.")

    tax, total = _totals(lines)
    total = r2(total + total_adjust)
    invoice = Invoice(
        doc_id=f"INV-{inv_number}", invoice_number=inv_number, vendor=vendor, buyer=BUYER,
        invoice_date=inv_date, contract_number=contract_no, lines=lines, tax=tax, total=total,
        notes=f"Remit to: {fake.street_address()}, {fake.city()}. {fake.sentence(nb_words=8)}")
    ledger = _ledger(rng, inv_date, vendor, prefix) + ledger_extra
    ledger = [e for i, e in enumerate(ledger) if case_no == 9 or e.invoice_number != inv_number]

    for i, a in enumerate(amendments, 1):
        files[f"amendment_{i:02d}.json"] = a
    for i, c in enumerate(credit_notes, 1):
        files[f"credit_note_{i:02d}.json"] = c
    files["invoice.json"] = invoice
    files["ledger.json"] = ledger
    files["expected.json"] = Expected(verdict=verdict, failed_rules=failed, cause=cause,
                                      expected_overcharge=overcharge)
    return files


def generate(pack_id: str = "freight_ratecard", seed: int = 42, out_dir: Path | None = None) -> list[Path]:
    """(Re)write case_01..case_15 for ``pack_id``; returns the case folders."""
    if pack_id not in PACK_DIRS:
        raise ValueError(f"unknown pack '{pack_id}'")
    out = Path(out_dir) if out_dir else PACK_DIRS[pack_id]
    out.mkdir(parents=True, exist_ok=True)
    fake = Faker("en_US")
    fake.seed_instance(seed)
    contract = _contract(random.Random(seed))
    paths = []
    for n in range(1, 16):
        case_dir = out / f"case_{n:02d}"
        if case_dir.exists():
            shutil.rmtree(case_dir)
        case_dir.mkdir(parents=True)
        files = _build_case(n, contract, seed, fake)
        for name in sorted(files):
            _write(case_dir / name, files[name])
        paths.append(case_dir)
    return paths


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Generate synthetic VerdictIQ freight cases.")
    ap.add_argument("--pack", default="freight_ratecard")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    for p in generate(args.pack, args.seed, args.out):
        print(p)


if __name__ == "__main__":
    main()
