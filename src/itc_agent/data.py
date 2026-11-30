"""Loading a reconciliation case from disk.

A case folder holds what an accountant actually has at month end:
  case.json            client name, GSTIN, tax period
  books.csv            purchase register exported from the accounting software
  gstr2b.json          GSTR-2B for the period (trimmed version of the portal's JSON shape)
  gstr2b_next.json     GSTR-2B for the following period, if available (catches late filers)
  suppliers.json       supplier master: contact person, email, filing frequency
  answer.json          ground truth, used only by the eval runner (never shown to the agent)
"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, PrivateAttr

from .domain import inr

Source = Literal["books", "2b", "2b_next"]


class Invoice(BaseModel):
    id: str  # B01.. books, G01.. this period's 2B, N01.. next period's 2B
    source: Source
    gstin: str
    supplier_name: str
    invoice_no: str
    invoice_date: date
    taxable_value: float
    gst_rate: float
    itc: float  # IGST + CGST + SGST

    def line(self) -> str:
        return (
            f"{self.id} | {self.gstin} | {self.supplier_name} | {self.invoice_no} | {self.invoice_date} | "
            f"taxable {inr(self.taxable_value)} @ {self.gst_rate:g}% | ITC {inr(self.itc)}"
        )


class Supplier(BaseModel):
    gstin: str
    name: str
    contact_name: str
    email: str
    filing_frequency: str = "monthly"
    notes: str = ""


class CaseData(BaseModel):
    name: str
    title: str = ""
    client_name: str
    client_gstin: str
    period: str  # YYYY-MM
    books: list[Invoice]
    gstr2b: list[Invoice]
    gstr2b_next: list[Invoice]
    suppliers: dict[str, Supplier]

    _idx: dict[str, Invoice] = PrivateAttr(default_factory=dict)

    def row(self, row_id: str) -> Invoice | None:
        if not self._idx:
            self._idx = {r.id: r for r in [*self.books, *self.gstr2b, *self.gstr2b_next]}
        return self._idx.get(row_id)


def _num(s: str) -> float:
    return round(float(str(s).replace(",", "").strip() or 0), 2)


def load_books(path: Path) -> list[Invoice]:
    rows: list[Invoice] = []
    with path.open(newline="", encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f), start=1):
            rows.append(
                Invoice(
                    id=f"B{i:02d}",
                    source="books",
                    gstin=r["party_gstin"].strip().upper(),
                    supplier_name=r["party_name"].strip(),
                    invoice_no=r["supplier_invoice_no"].strip(),
                    invoice_date=date.fromisoformat(r["supplier_invoice_date"].strip()),
                    taxable_value=_num(r["taxable_value"]),
                    gst_rate=_num(r["gst_rate"]),
                    itc=round(_num(r["igst"]) + _num(r["cgst"]) + _num(r["sgst"]), 2),
                )
            )
    return rows


def flatten_2b(doc: dict, prefix: str, source: Source) -> list[Invoice]:
    """Flatten the portal-style nested JSON (docdata.b2b[].inv[].items[]) into one row per invoice."""
    rows: list[Invoice] = []
    for sup in doc.get("docdata", {}).get("b2b", []):
        for inv in sup.get("inv", []):
            items = inv.get("items", [])
            rows.append(
                Invoice(
                    id=f"{prefix}{len(rows) + 1:02d}",
                    source=source,
                    gstin=sup["ctin"].upper(),
                    supplier_name=sup.get("trdnm", ""),
                    invoice_no=inv["inum"],
                    invoice_date=datetime.strptime(inv["dt"], "%d-%m-%Y").date(),
                    taxable_value=round(sum(it["txval"] for it in items), 2),
                    gst_rate=float(items[0]["rt"]) if items else 0.0,
                    itc=round(sum(it.get("igst", 0) + it.get("cgst", 0) + it.get("sgst", 0) for it in items), 2),
                )
            )
    return rows


def load_case(path: str | Path) -> CaseData:
    p = Path(path)
    meta = json.loads((p / "case.json").read_text())
    nxt = p / "gstr2b_next.json"
    suppliers = [Supplier(**s) for s in json.loads((p / "suppliers.json").read_text())]
    return CaseData(
        name=p.name,
        title=meta.get("title", ""),
        client_name=meta["client_name"],
        client_gstin=meta["client_gstin"],
        period=meta["period"],
        books=load_books(p / "books.csv"),
        gstr2b=flatten_2b(json.loads((p / "gstr2b.json").read_text()), "G", "2b"),
        gstr2b_next=flatten_2b(json.loads(nxt.read_text()), "N", "2b_next") if nxt.exists() else [],
        suppliers={s.gstin: s for s in suppliers},
    )
