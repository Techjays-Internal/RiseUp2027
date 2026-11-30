"""Synthetic case generator: realistic purchase registers and GSTR-2B files with planted problems.

Every company, GSTIN, person and email here is invented (emails use the reserved .example domain).
Ground truth (answer.json) is produced by construction, so the eval knows the right answer for
every row. Run:  uv run itc gen
"""

from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from .domain import GSTIN_CHARS, gst_split, make_gstin

CLIENT_NAME = "Kaveri Packaging Pvt Ltd"
CLIENT_STATE = "33"  # Tamil Nadu
CLIENT_GSTIN = make_gstin(CLIENT_STATE, "AAKCK4821M")
PERIOD = (2026, 10)
FY = "26-27"

# key, trade name, state code, PAN, contact, invoice number style
_SUP = [
    ("A", "Sri Lakshmi Polymers", "33", "ABQFS4821K", "R. Lakshmi Narayanan", "SLP/{fy}/{n:03d}"),
    ("B", "Annai Corrugated Boxes", "33", "AAJFA7312P", "S. Selvi", "INV-{n:04d}"),
    ("C", "Deccan Inks & Coatings", "36", "AACCD5590R", "P. Venkat Rao", "DIC/{n}"),
    ("D", "Coimbatore Steel Strapping", "33", "AAGFC2218M", "K. Arumugam", "CSS-{n:04d}"),
    ("E", "Bharat Adhesives", "27", "AABCB9043Q", "N. Kulkarni", "BA/{fy}/{n:04d}"),
    ("F", "Malabar Paper Mills", "32", "AAECM6671H", "T. Joseph", "MPM{n:05d}"),
    ("G", "Shree Ganesh Chemicals", "24", "AAKFS3305D", "H. Patel", "SGC/{n}/{fy}"),
    ("H", "Hosur Pallets & Crates", "33", "ABCFH8154J", "M. Babu", "HPC-{n:03d}"),
    ("I", "Karnataka Films", "29", "AADCK1176L", "R. Gowda", "KF-2026-{n:03d}"),
    ("J", "Sai Tapes & Labels", "36", "AAOFS7742N", "V. Reddy", "STL{n:04d}"),
    ("K", "Vel Murugan Engineering Works", "33", "AFZPV2209C", "Vel Murugan", "VMT/{n:03d}"),
    ("L", "Pune Print Solutions", "27", "AAHCP4467E", "S. Joshi", "PPS-{n:04d}"),
]
SUPPLIERS = {
    k: {
        "key": k,
        "name": name,
        "state": st,
        "gstin": make_gstin(st, pan),
        "contact": contact,
        "style": style,
        "email": "accounts@" + "".join(ch for ch in name.lower() if ch.isalnum()) + ".example",
        "filing_frequency": "quarterly (QRMP), uploads invoices monthly via IFF" if k == "G" else "monthly",
    }
    for k, name, st, pan, contact, style in _SUP
}


@dataclass(eq=False)
class Row:
    sup: dict
    inum: str
    dt: date
    taxable: float
    rate: float
    gstin: str = ""
    seq: int = 0
    id: str = ""

    def __post_init__(self):
        self.gstin = self.gstin or self.sup["gstin"]

    def tax(self) -> tuple[float, float, float]:
        return gst_split(self.taxable, self.rate, self.sup["state"], CLIENT_STATE)

    def itc(self) -> float:
        return round(sum(self.tax()), 2)


@dataclass
class Expect:
    row: Row
    category: str
    linked: Row | None = None


@dataclass
class Builder:
    name: str
    tests: str
    seed: int
    books: list[Row] = field(default_factory=list)
    g: list[Row] = field(default_factory=list)
    n: list[Row] = field(default_factory=list)
    exp: list[Expect] = field(default_factory=list)
    dups: list[tuple[Row, Row, Row]] = field(default_factory=list)

    def __post_init__(self):
        self.rng = random.Random(self.seed)
        self._counter = {k: self.rng.randint(100, 900) for k in SUPPLIERS}
        self._seq = 0

    # -- primitives --------------------------------------------------------------------------
    def sup(self, key: str | None = None) -> dict:
        return SUPPLIERS[key] if key else SUPPLIERS[self.rng.choice(list(SUPPLIERS))]

    def inum(self, s: dict) -> str:
        self._counter[s["key"]] += self.rng.randint(1, 6)
        return s["style"].format(n=self._counter[s["key"]], fy=FY)

    def row(self, s: dict, inum: str | None = None, dt: date | None = None, taxable: float | None = None, rate: float | None = None, month: int = PERIOD[1], gstin: str = "") -> Row:
        self._seq += 1
        return Row(
            sup=s,
            inum=inum or self.inum(s),
            dt=dt or date(PERIOD[0], month, self.rng.randint(1, 28)),
            taxable=taxable if taxable is not None else float(self.rng.randrange(6000, 150001, 500)),
            rate=rate if rate is not None else (5.0 if s["key"] in "BF" and self.rng.random() < 0.5 else 18.0),
            gstin=gstin,
            seq=self._seq,
        )

    def copy(self, r: Row, **kw) -> Row:
        self._seq += 1
        d = dict(sup=r.sup, inum=r.inum, dt=r.dt, taxable=r.taxable, rate=r.rate, gstin=r.gstin, seq=self._seq)
        d.update(kw)
        return Row(**d)

    # -- scenarios ---------------------------------------------------------------------------
    def clean(self, k: int = 1, sup: str | None = None, **kw) -> "Builder":
        for _ in range(k):
            b = self.row(self.sup(sup), **kw)
            g = self.copy(b)
            self.books.append(b)
            self.g.append(g)
            self.exp.append(Expect(b, "MATCHED", g))
        return self

    def typo_inum(self, sup: str, books_no: str, g_no: str, **kw) -> "Builder":
        b = self.row(self.sup(sup), inum=books_no, **kw)
        g = self.copy(b, inum=g_no)
        self.books.append(b)
        self.g.append(g)
        self.exp.append(Expect(b, "TYPO_MATCH", g))
        return self

    def gstin_typo(self, sup: str, **kw) -> "Builder":
        s = self.sup(sup)
        good = s["gstin"]
        pos = self.rng.choice([7, 8, 9, 10])  # a PAN digit
        wrong = good[:pos] + self.rng.choice([c for c in "0123456789" if c != good[pos]]) + good[pos + 1 :]
        g = self.row(s, **kw)
        b = self.copy(g, gstin=wrong)
        self.books.append(b)
        self.g.append(g)
        self.exp.append(Expect(b, "TYPO_MATCH", g))
        return self

    def value_mismatch(self, sup: str, books_taxable: float | None = None, g_taxable: float | None = None, books_rate: float = 18.0, g_rate: float = 18.0, **kw) -> "Builder":
        b = self.row(self.sup(sup), taxable=books_taxable, rate=books_rate, **kw)
        g = self.copy(b, taxable=g_taxable if g_taxable is not None else b.taxable, rate=g_rate)
        self.books.append(b)
        self.g.append(g)
        self.exp.append(Expect(b, "VALUE_MISMATCH", g))
        return self

    def late(self, sup: str, **kw) -> "Builder":
        b = self.row(self.sup(sup), **kw)
        nrow = self.copy(b)
        self.books.append(b)
        self.n.append(nrow)
        self.exp.append(Expect(b, "FILED_LATE", nrow))
        return self

    def not_filed(self, sup: str, **kw) -> "Builder":
        b = self.row(self.sup(sup), **kw)
        self.books.append(b)
        self.exp.append(Expect(b, "NOT_FILED"))
        return self

    def duplicate(self, sup: str, variant_no: str | None = None, **kw) -> "Builder":
        b1 = self.row(self.sup(sup), **kw)
        b2 = self.copy(b1, inum=variant_no or b1.inum)
        g = self.copy(b1)
        self.books += [b1, b2]
        self.g.append(g)
        self.dups.append((b1, b2, g))  # expectations are set in resolve(), once row order is final
        return self

    def missing_in_books(self, sup: str, **kw) -> "Builder":
        g = self.row(self.sup(sup), **kw)
        self.g.append(g)
        self.exp.append(Expect(g, "MISSING_IN_BOOKS"))
        return self

    def noise_next(self, k: int = 3, sups: str | None = None) -> "Builder":
        """Next period's own invoices (dated November): evidence the agent must NOT pair with October rows."""
        for i in range(k):
            s = self.sup(sups[i % len(sups)] if sups else None)
            self.n.append(self.row(s, month=PERIOD[1] + 1))
        return self

    # -- output ------------------------------------------------------------------------------
    def resolve(self) -> None:
        self.books.sort(key=lambda r: (r.dt, r.seq))
        for i, r in enumerate(self.books, 1):
            r.id = f"B{i:02d}"
        for prefix, rows in (("G", self.g), ("N", self.n)):
            rows.sort(key=lambda r: (r.gstin, r.dt, r.seq))
            for i, r in enumerate(rows, 1):
                r.id = f"{prefix}{i:02d}"
        # Exact matching takes book rows in id order, so for identical duplicates the earlier row is the
        # MATCHED one. A copy with a different-looking number is never an exact match, so it is the duplicate.
        for b1, b2, g in self.dups:
            first, second = (b1, b2) if (b1.inum != b2.inum or b1.id < b2.id) else (b2, b1)
            self.exp += [Expect(first, "MATCHED", g), Expect(second, "DUPLICATE_IN_BOOKS", first)]
        # Guard against accidental collisions from random invoice numbers.
        keys = [(r.gstin, r.inum.upper()) for r in self.books if not any(r is d[1] or r is d[0] for d in self.dups)]
        assert len(keys) == len(set(keys)), f"{self.name}: duplicate invoice numbers generated by accident"
        gkeys = [(r.gstin, r.inum.upper()) for r in self.g]
        assert len(gkeys) == len(set(gkeys)), f"{self.name}: duplicate 2B invoice numbers"

    def write(self, root: Path) -> dict:
        self.resolve()
        d = root / self.name
        d.mkdir(parents=True, exist_ok=True)
        (d / "case.json").write_text(json.dumps({"client_name": CLIENT_NAME, "client_gstin": CLIENT_GSTIN, "period": f"{PERIOD[0]}-{PERIOD[1]:02d}"}, indent=2) + "\n")
        with (d / "books.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["voucher_no", "voucher_date", "party_name", "party_gstin", "supplier_invoice_no", "supplier_invoice_date", "taxable_value", "gst_rate", "igst", "cgst", "sgst"])
            for i, r in enumerate(self.books, 1):
                igst, cgst, sgst = r.tax()
                vdate = r.dt + timedelta(days=self.rng.randint(0, 3))
                w.writerow([f"PUR/{FY}/{400 + i:04d}", vdate.isoformat(), r.sup["name"], r.gstin, r.inum, r.dt.isoformat(), f"{r.taxable:.2f}", f"{r.rate:g}", f"{igst:.2f}", f"{cgst:.2f}", f"{sgst:.2f}"])
        (d / "gstr2b.json").write_text(json.dumps(self._portal_json(self.g, PERIOD[1]), indent=1) + "\n")
        (d / "gstr2b_next.json").write_text(json.dumps(self._portal_json(self.n, PERIOD[1] + 1), indent=1) + "\n")
        (d / "suppliers.json").write_text(
            json.dumps(
                [
                    {"gstin": s["gstin"], "name": s["name"], "contact_name": s["contact"], "email": s["email"], "filing_frequency": s["filing_frequency"]}
                    for s in SUPPLIERS.values()
                ],
                indent=2,
            )
            + "\n"
        )
        answer = self._answer()
        (d / "answer.json").write_text(json.dumps(answer, indent=2) + "\n")
        return answer

    def _portal_json(self, rows: list[Row], month: int) -> dict:
        groups: dict[str, list[Row]] = {}
        for r in rows:
            groups.setdefault(r.gstin, []).append(r)
        b2b = []
        for gstin, invs in groups.items():
            s = invs[0].sup
            b2b.append(
                {
                    "ctin": gstin,
                    "trdnm": s["name"].upper(),
                    "supprd": f"{month:02d}{PERIOD[0]}",
                    "supfildt": f"{self.rng.randint(5, 11):02d}-{month + 1:02d}-{PERIOD[0]}",
                    "inv": [
                        {
                            "inum": r.inum,
                            "dt": r.dt.strftime("%d-%m-%Y"),
                            "val": round(r.taxable + r.itc(), 2),
                            "pos": CLIENT_STATE,
                            "rev": "N",
                            "itcavl": "Y",
                            "items": [dict(zip(("igst", "cgst", "sgst"), r.tax()), num=1, rt=r.rate, txval=r.taxable, cess=0)],
                        }
                        for r in invs
                    ],
                }
            )
        return {"gstin": CLIENT_GSTIN, "rtnprd": f"{month:02d}{PERIOD[0]}", "docdata": {"b2b": b2b}}

    def _answer(self) -> dict:
        rows, chase = {}, {}
        s = dict(books_itc=0.0, claim_now=0.0, at_risk=0.0, claim_next_period=0.0, not_claimable=0.0, unrecorded_in_books=0.0)
        for e in sorted(self.exp, key=lambda e: e.row.id):
            rows[e.row.id] = {"category": e.category, "linked_id": e.linked.id if e.linked else None}
            r, l = e.row, e.linked
            if e.category == "MISSING_IN_BOOKS":
                s["unrecorded_in_books"] += r.itc()
                continue
            s["books_itc"] += r.itc()
            if e.category in ("MATCHED", "TYPO_MATCH"):
                s["claim_now"] += min(r.itc(), l.itc())
            elif e.category == "VALUE_MISMATCH":
                s["claim_now"] += min(r.itc(), l.itc())
                s["at_risk"] += max(0.0, r.itc() - l.itc())
                if r.itc() > l.itc():
                    chase.setdefault(r.gstin, []).append(r.id)
            elif e.category == "FILED_LATE":
                s["claim_next_period"] += r.itc()
            elif e.category == "NOT_FILED":
                s["at_risk"] += r.itc()
                chase.setdefault(r.gstin, []).append(r.id)
            elif e.category == "DUPLICATE_IN_BOOKS":
                s["not_claimable"] += r.itc()
        return {
            "case": self.name,
            "tests": self.tests,
            "rows": rows,
            "summary": {k: round(v, 2) for k, v in s.items()},
            "emails": {g: sorted(ids) for g, ids in sorted(chase.items())},
        }


def build_cases() -> list[Builder]:
    oct_ = lambda d: date(2026, 10, d)  # noqa: E731
    cases = [
        Builder("case_00", "Demo month from the problem statement: one match, a format typo, a non-filer, a value mismatch, a duplicate. Books ITC 61,650 -> claim 40,050, at risk 14,400, not claimable 7,200.", 0)
        .clean(sup="B", inum="INV-1021", taxable=100000.0, rate=18.0, dt=oct_(3))
        .typo_inum("H", "INV-0042", "INV-042", taxable=50000.0, rate=18.0, dt=oct_(7))
        .not_filed("C", inum="INV-2210", taxable=70000.0, rate=18.0, dt=oct_(12))
        .value_mismatch("D", inum="INV-0310", books_taxable=30000.0, g_taxable=20000.0, dt=oct_(16))
        .duplicate("E", inum="INV-0907", taxable=40000.0, rate=18.0, dt=oct_(21))
        .clean(sup="F", inum="MPM00218", taxable=12500.0, rate=18.0, dt=oct_(25))
        .noise_next(2, sups="CB"),
        Builder("case_01", "Clean month: everything matches. The agent must not invent problems or draft emails.", 101).clean(12).noise_next(3),
        Builder("case_02", "Late filers: two October invoices appear only in November's 2B; one supplier filed November invoices but never the October one (trap).", 102)
        .clean(8).late("E").late("J").not_filed("L").noise_next(2, sups="LA"),
        Builder("case_03", "Books typos: one GSTIN mistyped by one digit (checksum fails), one invoice number written with a different financial-year format.", 103)
        .clean(8).gstin_typo("D").typo_inum("A", "SLP/26-27/118", "SLP/2026-27/118").noise_next(2),
        Builder("case_04", "Value mismatches both ways: supplier reported 5% instead of 18% (chase), supplier reported a higher taxable value than our invoice (claim books value, no chase).", 104)
        .clean(8).value_mismatch("J", books_rate=18.0, g_rate=5.0).value_mismatch("F", books_taxable=45000.0, g_taxable=54000.0).noise_next(2),
        Builder("case_05", "Adjacent-number trap: INV-0551 matched, INV-0552 (same supplier, same amount) is genuinely not filed, not a duplicate. Plus a real duplicate.", 105)
        .clean(7).clean(sup="B", inum="INV-0551", taxable=36000.0, rate=18.0, dt=oct_(9))
        .not_filed("B", inum="INV-0552", taxable=36000.0, rate=18.0, dt=oct_(14)).duplicate("H").noise_next(2),
        Builder("case_06", "Supplier reported invoices that are not in our books (missing bills), plus one non-filer.", 106)
        .clean(9).missing_in_books("I").missing_in_books("A").not_filed("D").noise_next(2),
        Builder("case_07", "Same invoice number and amount from two different suppliers: one is unfiled in books, the other is missing in books. They must not be paired.", 107)
        .clean(8).not_filed("L", inum="INV-778", taxable=64000.0, rate=18.0, dt=oct_(11))
        .missing_in_books("J", inum="INV-778", taxable=64000.0, rate=18.0, dt=oct_(13)).noise_next(2),
        Builder("case_08", "OCR and data-entry typos in invoice numbers (letter O for zero, I for one, missing zeros).", 108)
        .clean(8).typo_inum("K", "VMT/0O77", "VMT/077").typo_inum("I", "KF-2026-1I5", "KF-2026-115").typo_inum("J", "STL-88", "STL0088").noise_next(2),
        Builder("case_09", "One supplier stopped filing: three invoices missing, should become one email covering all three. One late filer from another supplier.", 109)
        .clean(7).not_filed("D").not_filed("D").not_filed("D").late("A").noise_next(3, sups="DAB"),
        Builder("case_10", "Mixed: duplicate, late filer, wrong rate in supplier's return (chase), invoice number missing a zero.", 110)
        .clean(10).duplicate("F").late("I").value_mismatch("E", books_rate=18.0, g_rate=5.0).typo_inum("H", "HPC-77", "HPC-077").noise_next(3),
        Builder("case_11", "Bigger month (20 book rows): two non-filers, a missing bill, a GSTIN typo, a late filer.", 111)
        .clean(16).not_filed("J").not_filed("C").missing_in_books("B").gstin_typo("L").late("F").noise_next(3),
        Builder("case_12", "Duplicate entered with a different number format (looks like a typo match but the 2B row is already used), plus non-filer, late filer, missing bill.", 112)
        .clean(10).duplicate("A", inum="SLP/26-27/204", variant_no="SLP-26-27-204").not_filed("H").late("D").missing_in_books("I").noise_next(3),
    ]
    return cases


def generate(root: Path) -> list[dict]:
    root.mkdir(parents=True, exist_ok=True)
    return [c.write(root) for c in build_cases()]
