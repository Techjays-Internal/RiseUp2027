"""Load the purchase register (CSV) and GSTR-2B (JSON) into the same Invoice shape.

After loading, both sides look identical to the matcher, so the matcher never
needs to know about CSV columns or the nested GSTR-2B structure.
"""

import csv
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from gst_recon.data.models import Invoice

CENT = Decimal("0.01")


def _amount(items: list[dict], field: str) -> Decimal:
    """Sum one amount over invoice items, as exact rupees and paise."""
    return sum((Decimal(str(i[field])) for i in items), Decimal(0)).quantize(CENT)


def load_books(path: Path) -> list[Invoice]:
    with open(path, newline="") as f:
        return [
            Invoice(
                ref=row["row_id"],
                gstin=row["gstin"].strip().upper(),
                vendor_name=row["vendor_name"],
                invoice_no=row["invoice_no"].strip(),
                invoice_date=date.fromisoformat(row["invoice_date"]),
                taxable_value=Decimal(row["taxable_value"]),
                igst=Decimal(row["igst"]),
                cgst=Decimal(row["cgst"]),
                sgst=Decimal(row["sgst"]),
            )
            for row in csv.DictReader(f)
        ]


def load_gstr2b(path: Path) -> list[Invoice]:
    doc = json.loads(Path(path).read_text(), parse_float=Decimal)  # never go through float
    invoices = []
    for supplier in doc["data"]["docdata"]["b2b"]:
        for inv in supplier["inv"]:
            items = inv["items"]
            invoices.append(
                Invoice(
                    ref=f"{supplier['ctin']}|{inv['inum']}",
                    gstin=supplier["ctin"],
                    vendor_name=supplier["trdnm"],
                    invoice_no=inv["inum"],
                    invoice_date=datetime.strptime(inv["dt"], "%d-%m-%Y").date(),
                    taxable_value=_amount(items, "txval"),
                    igst=_amount(items, "igst"),
                    cgst=_amount(items, "cgst"),
                    sgst=_amount(items, "sgst"),
                )
            )
    return invoices
