"""Deterministic synthetic accounts-payable data and labelled invoice cases.

Everything is invented: vendors, POs, receipts and invoices. No customer data.
Each case's expected answer comes from `oracle()`, a direct implementation of
policy.py, and must agree with the label the scenario intended.
"""

from __future__ import annotations

import json
import random
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from . import config, db
from .policy import MONEY_EPS, PRICE_TOLERANCE

SEED = 2027
BASE_DATE = date(2026, 11, 2)
BILL_TO = ("Brightline Robotics Ltd.", "14 Harbour Road, Port Avery")

CATALOG = [
    ("PAP-A4-500", "A4 copy paper, 500 sheets", 6.40),
    ("TON-58A", "Toner cartridge 58A", 89.00),
    ("CHR-ERG-01", "Ergonomic office chair", 245.00),
    ("MON-27-4K", "27-inch 4K monitor", 329.00),
    ("KBD-MEC-02", "Mechanical keyboard", 74.50),
    ("CBL-HDMI-2", "HDMI cable 2 m", 8.90),
    ("BOX-CRT-L", "Shipping carton, large", 2.15),
    ("TAP-PKG-48", "Packing tape 48 mm", 3.20),
    ("GLV-NIT-M", "Nitrile gloves, box of 100", 11.75),
    ("CLN-SPR-1L", "Surface cleaner spray 1 L", 4.60),
    ("LAB-PIP-10", "Pipette tips 10 ul, rack of 96", 18.30),
    ("SSD-1TB-N", "1 TB NVMe SSD", 96.00),
    ("RTR-WIFI-6", "Wi-Fi 6 router", 139.00),
    ("BLB-LED-9W", "LED bulb 9 W", 2.85),
    ("SVC-SUP-HR", "On-site IT support, per hour", 65.00),
]
PREFIXES = [
    "Bluefin", "Kestrel", "Larkspur", "Copperleaf", "Ridgeway", "Tidewater", "Summit",
    "Harborview", "Juniper", "Granite", "Maplewood", "Cobalt", "Silverline", "Redwood",
    "Northgate", "Elmstead", "Foxglove", "Ironbark", "Lakeshore", "Oakridge", "Pinecrest",
    "Saltmarsh", "Thornfield", "Westbrook",
]
SUFFIXES = [
    "Office Supply", "Industrial Parts", "IT Services", "Packaging", "Facility Services",
    "Logistics", "Print Co", "Electrical", "Lab Supplies", "Hardware",
]
STREETS = ["Mill Lane", "Station Road", "Quay Street", "Orchard Way", "Bridge Street", "Canal Walk"]
TOWNS = ["Eastmoor", "Kingsfield", "Larkhaven", "Southwick", "Port Avery"]


@dataclass
class Vendor:
    vendor_id: str
    name: str
    tax_id: str
    status: str
    address: str


@dataclass
class POLine:
    line_no: int
    sku: str
    description: str
    qty_ordered: int
    unit_price: float


@dataclass
class PurchaseOrder:
    po_number: str
    vendor_id: str
    status: str
    order_date: str
    lines: list[POLine]
    received: dict[str, int]

    @property
    def skus(self) -> set[str]:
        return {line.sku for line in self.lines}


@dataclass
class InvoiceLine:
    sku: str
    description: str
    qty: int
    unit_price: float
    amount: float = 0.0


@dataclass
class InvoiceDoc:
    case_id: str
    layout: str
    vendor_name: str
    vendor_tax_id: str
    vendor_address: str
    invoice_number: str
    invoice_date: str
    po_number: str | None
    lines: list[InvoiceLine]
    tax_rate: float
    subtotal: float
    tax: float
    total: float
    notes: list[str] = field(default_factory=list)


class World:
    """The synthetic AP system: vendor master, POs, receipts, invoice history."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.vendors: dict[str, Vendor] = {}
        self.pos: dict[str, PurchaseOrder] = {}
        self.history: list[dict] = []
        names = [f"{p} {s}" for p in PREFIXES for s in SUFFIXES]
        rng.shuffle(names)
        self._names = iter(names)
        self._vendor_seq = 1000
        self._po_seq = 24000
        self._receipt_seq = 5000

    # --- master data -------------------------------------------------------
    def new_vendor(self, status: str = "active", register: bool = True) -> Vendor:
        self._vendor_seq += 1
        rng = self.rng
        vendor = Vendor(
            vendor_id=f"V-{self._vendor_seq}",
            name=next(self._names),
            tax_id=f"TX-{rng.randint(10, 99)}-{rng.randint(1_000_000, 9_999_999)}",
            status=status,
            address=f"{rng.randint(2, 180)} {rng.choice(STREETS)}, {rng.choice(TOWNS)}",
        )
        if register:
            self.vendors[vendor.vendor_id] = vendor
            for _ in range(rng.randint(0, 2)):  # unrelated past invoices
                self.history.append({
                    "vendor_id": vendor.vendor_id,
                    "invoice_number": f"INV-{rng.randint(10000, 49999)}",
                    "invoice_date": self._date(-rng.randint(40, 200)),
                    "total": round(rng.uniform(50, 4000), 2),
                    "po_number": None,
                    "status": "paid",
                })
        return vendor

    def new_po(self, vendor: Vendor, status: str = "open", receipt: str = "full",
               exclude_skus: set[str] | None = None) -> PurchaseOrder:
        self._po_seq += 1
        items = self._pick_items(self.rng.randint(1, 3), exclude_skus or set())
        lines = [
            POLine(i + 1, sku, desc, self.rng.randint(2, 40), price)
            for i, (sku, desc, price) in enumerate(items)
        ]
        received = {
            line.sku: line.qty_ordered if receipt == "full" else line.qty_ordered // 2
            for line in lines
        }
        po = PurchaseOrder(f"PO-{self._po_seq}", vendor.vendor_id, status,
                           self._date(-self.rng.randint(15, 45)), lines, received)
        self.pos[po.po_number] = po
        return po

    def _pick_items(self, n: int, exclude: set[str]) -> list[tuple[str, str, float]]:
        return self.rng.sample([c for c in CATALOG if c[0] not in exclude], n)

    def _date(self, offset_days: int) -> str:
        return (BASE_DATE + timedelta(days=offset_days)).isoformat()

    # --- invoices ------------------------------------------------------------
    def lines_from_po(self, po: PurchaseOrder, qty: str = "received") -> list[InvoiceLine]:
        return [
            InvoiceLine(l.sku, l.description,
                        po.received[l.sku] if qty == "received" else l.qty_ordered, l.unit_price)
            for l in po.lines
        ]

    def random_lines(self, exclude: set[str]) -> list[InvoiceLine]:
        return [InvoiceLine(sku, desc, self.rng.randint(2, 20), price)
                for sku, desc, price in self._pick_items(self.rng.randint(1, 2), exclude)]

    def invoice(self, case_id: str, vendor: Vendor, po: PurchaseOrder | None,
                lines: list[InvoiceLine] | None = None, show_po: bool = True,
                vendor_name: str | None = None) -> InvoiceDoc:
        rng = self.rng
        if lines is None:
            assert po is not None
            lines = self.lines_from_po(po)
        for line in lines:
            line.amount = round(line.qty * line.unit_price, 2)
        subtotal = round(sum(l.amount for l in lines), 2)
        tax_rate = rng.choice([0.05, 0.08, 0.10])
        tax = round(subtotal * tax_rate, 2)
        return InvoiceDoc(
            case_id=case_id,
            layout=rng.choice(["A", "B"]),
            vendor_name=vendor_name or vendor.name,
            vendor_tax_id=vendor.tax_id,
            vendor_address=vendor.address,
            invoice_number=f"{rng.choice(['INV-', 'SI-', '2026-'])}{rng.randint(50000, 99999)}",
            invoice_date=self._date(rng.randint(0, 20)),
            po_number=po.po_number if (po and show_po) else None,
            lines=lines,
            tax_rate=tax_rate,
            subtotal=subtotal,
            tax=tax,
            total=round(subtotal + tax, 2),
            notes=[rng.choice(["Payment terms: Net 30.", "Payment terms: Net 45.",
                               "Please quote the invoice number with your payment."])],
        )

    def find_vendor(self, tax_id: str, name: str) -> Vendor | None:
        for v in self.vendors.values():
            if v.tax_id == tax_id:
                return v
        for v in self.vendors.values():
            if name.lower() in v.name.lower():
                return v
        return None


# --- scenarios: each builds world state + one invoice --------------------------
Scenario = Callable[[World, str], InvoiceDoc]


def sc_clean(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    return w.invoice(cid, v, w.new_po(v))


def sc_partial_receipt(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    return w.invoice(cid, v, w.new_po(v, receipt="partial"))  # bills exactly what arrived


def sc_price_within_tolerance(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    po = w.new_po(v)
    lines = w.lines_from_po(po)
    lines[0].unit_price = round(lines[0].unit_price * 1.01, 2)
    return w.invoice(cid, v, po, lines=lines)


def sc_missing_po_single_open(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    closed = w.new_po(v, status="closed")
    po = w.new_po(v, exclude_skus=closed.skus)
    return w.invoice(cid, v, po, show_po=False)


def sc_vendor_name_variant(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    variant = v.name + w.rng.choice([" LLC", " Ltd.", " & Co."])
    return w.invoice(cid, v, w.new_po(v), vendor_name=variant)


def sc_price_mismatch(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    po = w.new_po(v)
    lines = w.lines_from_po(po)
    i = w.rng.randrange(len(lines))
    lines[i].unit_price = round(lines[i].unit_price * w.rng.uniform(1.08, 1.20), 2)
    return w.invoice(cid, v, po, lines=lines)


def sc_qty_exceeds_receipt(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    po = w.new_po(v, receipt="partial")
    return w.invoice(cid, v, po, lines=w.lines_from_po(po, qty="ordered"))


def sc_item_not_on_po(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    po = w.new_po(v)
    lines = w.lines_from_po(po) + w.random_lines(exclude=po.skus)[:1]
    return w.invoice(cid, v, po, lines=lines)


def sc_math_error(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    doc = w.invoice(cid, v, w.new_po(v))
    doc.total = round(doc.total + w.rng.choice([10.00, 25.50, 100.00]), 2)
    return doc


def sc_po_not_found_missing(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    po = w.new_po(v)
    return w.invoice(cid, v, None, lines=w.random_lines(exclude=po.skus), show_po=False)


def sc_po_not_found_bogus(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    doc = w.invoice(cid, v, w.new_po(v))
    doc.po_number = f"PO-{w.rng.randint(80000, 89999)}"
    return doc


def sc_po_other_vendor(w: World, cid: str) -> InvoiceDoc:
    owner = w.new_vendor()
    po = w.new_po(owner)
    return w.invoice(cid, w.new_vendor(), po)


def sc_po_closed(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    return w.invoice(cid, v, w.new_po(v, status="closed"))


def sc_duplicate(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor()
    po = w.new_po(v)
    doc = w.invoice(cid, v, po)
    w.history.append({
        "vendor_id": v.vendor_id, "invoice_number": doc.invoice_number,
        "invoice_date": w._date(-3), "total": doc.total, "po_number": po.po_number,
        "status": "paid",
    })
    return doc


def sc_unknown_vendor(w: World, cid: str) -> InvoiceDoc:
    ghost = w.new_vendor(register=False)
    doc = w.invoice(cid, ghost, None, lines=w.random_lines(exclude=set()))
    doc.po_number = f"PO-{w.rng.randint(80000, 89999)}"
    return doc


def sc_blocked_vendor(w: World, cid: str) -> InvoiceDoc:
    v = w.new_vendor(status="blocked")
    return w.invoice(cid, v, w.new_po(v))


SCENARIOS: dict[str, tuple[Scenario, str, list[str], str]] = {
    # name: (builder, intended decision, intended codes, one-line description)
    "clean": (sc_clean, "APPROVE", [], "Matches its PO and receipt exactly"),
    "missing_po_single_open": (sc_missing_po_single_open, "APPROVE", [],
                               "No PO number on the invoice; vendor has exactly one matching open PO"),
    "price_mismatch": (sc_price_mismatch, "HOLD", ["PRICE_MISMATCH"],
                       "One unit price 8-20 % above the PO price"),
    "duplicate": (sc_duplicate, "REJECT", ["DUPLICATE_INVOICE"],
                  "Same vendor + invoice number already paid"),
    "unknown_vendor": (sc_unknown_vendor, "REJECT", ["UNKNOWN_VENDOR"],
                       "Vendor is not in the vendor master"),
    "partial_receipt": (sc_partial_receipt, "APPROVE", [],
                        "Only half the goods arrived and the invoice bills only what arrived"),
    "price_within_tolerance": (sc_price_within_tolerance, "APPROVE", [],
                               "One unit price 1 % above PO, inside the 2 % tolerance"),
    "vendor_name_variant": (sc_vendor_name_variant, "APPROVE", [],
                            "Vendor name has a suffix (LLC, Ltd.) not in the master; tax ID matches"),
    "qty_exceeds_receipt": (sc_qty_exceeds_receipt, "HOLD", ["QTY_EXCEEDS_RECEIPT"],
                            "Bills the full ordered quantity; only half was received"),
    "item_not_on_po": (sc_item_not_on_po, "HOLD", ["ITEM_NOT_ON_PO"],
                       "Extra line for an item that is not on the PO"),
    "po_not_found_missing": (sc_po_not_found_missing, "HOLD", ["PO_NOT_FOUND"],
                             "No PO number, and no open PO of the vendor has these items"),
    "po_closed": (sc_po_closed, "HOLD", ["PO_CLOSED"], "Referenced PO is closed"),
    "blocked_vendor": (sc_blocked_vendor, "REJECT", ["VENDOR_BLOCKED"], "Vendor is blocked"),
    "math_error": (sc_math_error, "HOLD", ["MATH_ERROR"], "Total does not equal subtotal + tax"),
    "po_other_vendor": (sc_po_other_vendor, "HOLD", ["PO_NOT_FOUND"],
                        "PO number belongs to a different vendor"),
    "po_not_found_bogus": (sc_po_not_found_bogus, "HOLD", ["PO_NOT_FOUND"],
                           "PO number on the invoice does not exist"),
}

# Case order is append-only so existing case ids and data stay stable as the set grows.
CASE_PLAN = [
    "clean", "missing_po_single_open", "price_mismatch", "duplicate", "unknown_vendor",
    "partial_receipt", "price_within_tolerance", "vendor_name_variant", "qty_exceeds_receipt",
    "item_not_on_po", "po_not_found_missing", "po_closed", "blocked_vendor", "math_error",
    "po_other_vendor",
]


def oracle(doc: InvoiceDoc, w: World) -> dict:
    """Apply policy.py to ground-truth data. Returns the expected outcome."""

    def out(decision: str, codes: list[str], vendor: Vendor | None = None,
            po: PurchaseOrder | None = None) -> dict:
        return {"decision": decision, "reason_codes": codes,
                "vendor_id": vendor.vendor_id if vendor else None,
                "po_number": po.po_number if po else None,
                "invoice_number": doc.invoice_number, "invoice_total": doc.total}

    vendor = w.find_vendor(doc.vendor_tax_id, doc.vendor_name)
    if vendor is None:
        return out("REJECT", ["UNKNOWN_VENDOR"])
    if vendor.status == "blocked":
        return out("REJECT", ["VENDOR_BLOCKED"], vendor)
    if any(h["vendor_id"] == vendor.vendor_id and h["invoice_number"] == doc.invoice_number
           for h in w.history):
        return out("REJECT", ["DUPLICATE_INVOICE"], vendor)

    if doc.po_number:
        po = w.pos.get(doc.po_number)
        if po is None or po.vendor_id != vendor.vendor_id:
            return out("HOLD", ["PO_NOT_FOUND"], vendor)
    else:
        skus = {l.sku for l in doc.lines}
        candidates = [p for p in w.pos.values()
                      if p.vendor_id == vendor.vendor_id and p.status == "open" and skus <= p.skus]
        if len(candidates) != 1:
            return out("HOLD", ["PO_NOT_FOUND"], vendor)
        po = candidates[0]
    if po.status == "closed":
        return out("HOLD", ["PO_CLOSED"], vendor, po)

    codes: list[str] = []
    by_sku = {l.sku: l for l in po.lines}
    for line in doc.lines:
        po_line = by_sku.get(line.sku)
        if po_line is None:
            codes.append("ITEM_NOT_ON_PO")
            continue
        if line.unit_price > po_line.unit_price * (1 + PRICE_TOLERANCE) + MONEY_EPS:
            codes.append("PRICE_MISMATCH")
        if line.qty > po.received.get(line.sku, 0):
            codes.append("QTY_EXCEEDS_RECEIPT")
    math_ok = (
        all(abs(l.amount - l.qty * l.unit_price) <= MONEY_EPS for l in doc.lines)
        and abs(doc.subtotal - sum(l.amount for l in doc.lines)) <= MONEY_EPS
        and abs(doc.total - (doc.subtotal + doc.tax)) <= MONEY_EPS
    )
    if not math_ok:
        codes.append("MATH_ERROR")
    codes = list(dict.fromkeys(codes))
    return out("HOLD" if codes else "APPROVE", codes, vendor, po)


# --- rendering -------------------------------------------------------------------
def _money(x: float) -> str:
    return f"{x:,.2f}"


def render_pdf(doc: InvoiceDoc, path: Path) -> None:
    labels = {
        "A": dict(title="INVOICE", tax_id="Tax ID", number="Invoice No:", date="Invoice Date:",
                  po="PO Number:", cols=("SKU", "Description", "Qty", "Unit Price", "Amount"),
                  sub="Subtotal", tax="Tax", total="Total Due"),
        "B": dict(title="TAX INVOICE", tax_id="VAT/Tax Reg. No.", number="Ref:", date="Date:",
                  po="Customer PO:", cols=("Description", "Code", "Quantity", "Rate", "Line Total"),
                  sub="Net", tax="Tax", total="Amount Payable"),
    }[doc.layout]
    nl = dict(new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf = FPDF()
    pdf.set_creation_date(datetime(2026, 11, 2, tzinfo=timezone.utc))  # fixed: byte-identical rebuilds
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 8, doc.vendor_name, **nl)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, doc.vendor_address, **nl)
    pdf.cell(0, 5, f"{labels['tax_id']}: {doc.vendor_tax_id}", **nl)
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, labels["title"], **nl)
    pdf.set_font("Helvetica", "", 10)
    fields = [(labels["number"], doc.invoice_number), (labels["date"], doc.invoice_date)]
    if doc.po_number:
        fields.append((labels["po"], doc.po_number))
    for label, value in fields:
        pdf.cell(35, 6, label)
        pdf.cell(0, 6, value, **nl)
    pdf.ln(3)
    pdf.cell(0, 6, f"Bill to: {BILL_TO[0]}, {BILL_TO[1]}", **nl)
    pdf.cell(0, 6, "All amounts in USD", **nl)
    pdf.ln(3)

    widths = (30, 70, 22, 30, 33) if doc.layout == "A" else (70, 30, 22, 30, 33)
    pdf.set_font("Helvetica", "B", 9)
    for w_, col in zip(widths, labels["cols"]):
        pdf.cell(w_, 7, col, border=1)
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for line in doc.lines:
        first = (line.sku, line.description) if doc.layout == "A" else (line.description, line.sku)
        cells = (*first, str(line.qty), _money(line.unit_price), _money(line.amount))
        for i, (w_, value) in enumerate(zip(widths, cells)):
            pdf.cell(w_, 7, value, border=1, align="R" if i >= 2 else "L")
        pdf.ln()
    pdf.ln(2)
    for label, value in [(labels["sub"], doc.subtotal),
                         (f"{labels['tax']} ({doc.tax_rate:.0%})", doc.tax),
                         (labels["total"], doc.total)]:
        pdf.cell(sum(widths) - 33, 6, label, align="R")
        pdf.cell(33, 6, _money(value), align="R", **nl)
    pdf.ln(4)
    for note in doc.notes:
        pdf.cell(0, 5, note, **nl)
    pdf.output(str(path))


# --- output ----------------------------------------------------------------------
def _write_db(w: World, path: Path) -> None:
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(db.SCHEMA)
    conn.executemany("INSERT INTO vendors VALUES (?,?,?,?,?)",
                     [(v.vendor_id, v.name, v.tax_id, v.status, v.address) for v in w.vendors.values()])
    for po in w.pos.values():
        conn.execute("INSERT INTO purchase_orders VALUES (?,?,?,?)",
                     (po.po_number, po.vendor_id, po.status, po.order_date))
        conn.executemany("INSERT INTO po_lines VALUES (?,?,?,?,?,?)",
                         [(po.po_number, l.line_no, l.sku, l.description, l.qty_ordered, l.unit_price)
                          for l in po.lines])
        for sku, qty in po.received.items():
            w._receipt_seq += 1
            conn.execute("INSERT INTO goods_receipts VALUES (?,?,?,?,?)",
                         (f"GR-{w._receipt_seq}", po.po_number, sku, qty, w._date(-5)))
    conn.executemany("INSERT INTO invoice_history VALUES (?,?,?,?,?,?)",
                     [(h["vendor_id"], h["invoice_number"], h["invoice_date"], h["total"],
                       h["po_number"], h["status"]) for h in w.history])
    conn.commit()
    conn.close()


def generate(seed: int = SEED, plan: list[str] | None = None) -> list[dict]:
    w = World(random.Random(seed))
    built = []
    for i, scenario in enumerate(plan or CASE_PLAN, start=1):
        builder, _, _, _ = SCENARIOS[scenario]
        built.append((scenario, builder(w, f"case-{i:03d}")))

    config.INVOICE_DIR.mkdir(parents=True, exist_ok=True)
    for old in config.INVOICE_DIR.glob("*.pdf"):
        old.unlink()
    config.EVALS_DIR.mkdir(parents=True, exist_ok=True)

    cases = []
    for scenario, doc in built:
        _, decision, codes, description = SCENARIOS[scenario]
        expected = oracle(doc, w)
        if (expected["decision"], expected["reason_codes"]) != (decision, codes):
            raise AssertionError(f"{doc.case_id} ({scenario}): oracle says {expected}, "
                                 f"scenario intended {decision} {codes}")
        pdf_path = config.INVOICE_DIR / f"{doc.case_id}.pdf"
        render_pdf(doc, pdf_path)
        cases.append({
            "case_id": doc.case_id,
            "scenario": scenario,
            "description": description,
            "invoice": str(pdf_path.relative_to(config.PROJECT_ROOT)),
            "expected": expected,
        })
    _write_db(w, config.DB_PATH)
    with open(config.EVALS_DIR / "cases.jsonl", "w") as f:
        for case in cases:
            f.write(json.dumps(case) + "\n")
    return cases
