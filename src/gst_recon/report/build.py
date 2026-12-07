"""Month-end reconciliation report for the CA: plain data, every number computed here, no LLM.

From the matcher's results it builds: counts and tax per status; ITC where books and GSTR-2B agree vs ITC at
risk; the same per vendor, largest risk first; one action item per invoice that is not MATCHED (with the
plain-language "what to do" from `STATUS_MEANING`); and an invoice-level table.

"Tax" of an invoice is the larger total tax of its books and 2B records, the same figure the agent's
summary tool shows. "At risk" = tax on invoices that are not MATCHED. These are reconciliation figures for CA
review, not an ITC eligibility computation: no GSTR-3B or Rule 36(4) logic until a CA validates the rules.
"""

import json
from decimal import Decimal
from pathlib import Path

from gst_recon.data.labelled import STATUS_MEANING
from gst_recon.data.models import Invoice, MatchResult, Status
from gst_recon.tools.load import load_books, load_gstr2b
from gst_recon.tools.match import reconcile

LABEL = (
    "For CA review. Not filing-ready: these are reconciliation results only. No GSTR-3B or Rule 36(4) "
    "eligibility logic is applied. 'ITC at risk' = tax on invoices whose status is not MATCHED."
)
PAISE = Decimal("0.01")


def read_period(gstr2b_path: Path) -> str:
    """'102026' in GSTR-2B's rtnprd becomes '2026-10'."""
    rtnprd = str(json.loads(Path(gstr2b_path).read_text())["data"].get("rtnprd", ""))
    return f"{rtnprd[2:]}-{rtnprd[:2]}" if len(rtnprd) == 6 else "unknown-period"


def report_from_data(data_dir: Path, tolerance: Decimal = Decimal("0")) -> dict:
    books = load_books(data_dir / "purchase_register.csv")
    b2b = load_gstr2b(data_dir / "gstr2b.json")
    records = {i.ref: i for i in books + b2b}
    return build_report(reconcile(books, b2b, tolerance), records, read_period(data_dir / "gstr2b.json"))


def build_report(results: list[MatchResult], records: dict[str, Invoice], period: str) -> dict:
    books_names = {r.gstin: r.vendor_name for r in records.values() if "|" not in r.ref}
    invoices = [_invoice_row(r, records, books_names) for r in results]
    invoices.sort(key=lambda i: (i["status"] == Status.MATCHED, -i["tax"], i["invoice_no"]))

    totals = {s.value: {"count": 0, "tax": Decimal(0)} for s in Status}
    vendors: dict[str, dict] = {}
    for i in invoices:
        totals[i["status"]]["count"] += 1
        totals[i["status"]]["tax"] += i["tax"]
        v = vendors.setdefault(
            i["gstin"],
            {"gstin": i["gstin"], "vendor_name": i["vendor_name"], "invoices": 0, "issues": 0,
             "itc_agreed": Decimal(0), "itc_at_risk": Decimal(0)},
        )  # fmt: skip
        v["invoices"] += 1
        if i["status"] == Status.MATCHED:
            v["itc_agreed"] += i["tax"]
        else:
            v["issues"] += 1
            v["itc_at_risk"] += i["tax"]

    at_risk = [i for i in invoices if i["status"] != Status.MATCHED]
    actions = [
        {"priority": n, "invoice_no": i["invoice_no"], "gstin": i["gstin"], "vendor_name": i["vendor_name"],
         "status": i["status"], "tax_at_risk": i["tax"], "what_it_means": STATUS_MEANING[i["status"]][0],
         "what_to_do": STATUS_MEANING[i["status"]][1], "detail": i["reason"]}
        for n, i in enumerate(at_risk, start=1)
    ]  # fmt: skip
    return {
        "period": period,
        "label": LABEL,
        "itc": {
            "agreed": totals[Status.MATCHED]["tax"],
            "at_risk": sum((i["tax"] for i in at_risk), Decimal(0)),
            "invoices_total": len(invoices),
            "invoices_at_risk": len(at_risk),
        },
        "totals": {s: t for s, t in totals.items() if t["count"]},
        "vendors": sorted(vendors.values(), key=lambda v: (-v["itc_at_risk"], -v["itc_agreed"], v["gstin"])),
        "actions": actions,
        "invoices": invoices,
    }


def _invoice_row(r: MatchResult, records: dict[str, Invoice], books_names: dict[str, str]) -> dict:
    books = [records[x] for x in r.books_refs]
    b2b = [records[x] for x in r.b2b_refs]
    first = (books or b2b)[0]
    gstin = (b2b or books)[0].gstin  # 2B's GSTIN is the valid one when the books have a typo
    return {
        "status": r.status,
        "invoice_no": first.invoice_no,
        "invoice_no_2b": b2b[0].invoice_no if b2b else "",
        "gstin": gstin,
        "vendor_name": books[0].vendor_name if books else books_names.get(gstin, b2b[0].vendor_name),
        "invoice_date": first.invoice_date.isoformat(),
        "books_rows": len(books),
        "books_taxable": books[0].taxable_value if books else None,
        "books_tax": books[0].total_tax if books else None,
        "b2b_taxable": b2b[0].taxable_value if b2b else None,
        "b2b_tax": b2b[0].total_tax if b2b else None,
        "tax": max(x.total_tax for x in books + b2b).quantize(PAISE),
        "reason": r.reason,
    }


def to_json(report: dict) -> str:
    """Amounts as fixed two-decimal strings, so the JSON shows exactly what the Excel and summary show."""
    return json.dumps(report, indent=2, default=lambda d: str(d.quantize(PAISE)) if isinstance(d, Decimal) else str(d))
