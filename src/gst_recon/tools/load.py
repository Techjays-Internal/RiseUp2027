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


class DataError(ValueError):
    """A problem in an input file, named by file and line so a person can fix it. We stop rather than
    reconcile partial data: a silently skipped row would show up as a wrong ONLY_IN_2B."""


def _decimal(value, field: str) -> Decimal:
    try:
        return Decimal(str(value).strip())
    except ArithmeticError:  # decimal.InvalidOperation
        raise ValueError(f"{field} is not a number: {value!r}") from None


def _amount(items: list[dict], field: str) -> Decimal:
    """Sum one amount over invoice items, as exact rupees and paise."""
    return sum((_decimal(i[field], field) for i in items), Decimal(0)).quantize(CENT)


def _book_row(row: dict) -> Invoice:
    return Invoice(
        ref=row["row_id"],
        gstin=row["gstin"].strip().upper(),
        vendor_name=row["vendor_name"],
        invoice_no=row["invoice_no"].strip(),
        invoice_date=date.fromisoformat(row["invoice_date"]),
        **{f: _decimal(row[f], f) for f in ("taxable_value", "igst", "cgst", "sgst")},
    )


def load_books(path: Path) -> list[Invoice]:
    with open(path, newline="") as f:
        invoices = []
        for line, row in enumerate(csv.DictReader(f), start=2):  # line 1 is the header
            try:
                invoices.append(_book_row(row))
            except (KeyError, ValueError, AttributeError) as e:
                raise DataError(f"{Path(path).name} line {line}: {_describe(e)}") from None
        return invoices


def load_gstr2b(path: Path) -> list[Invoice]:
    try:
        doc = json.loads(Path(path).read_text(), parse_float=Decimal)  # never go through float
        suppliers = doc["data"]["docdata"]["b2b"]
    except (KeyError, TypeError, ValueError) as e:
        raise DataError(f"{Path(path).name}: not a GSTR-2B document ({_describe(e)})") from None
    invoices = []
    for supplier in suppliers:
        for inv in supplier.get("inv", []):
            try:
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
            except (KeyError, TypeError, ValueError) as e:
                where = f"supplier {supplier.get('ctin', '?')} invoice {inv.get('inum', '?')}"
                raise DataError(f"{Path(path).name} {where}: {_describe(e)}") from None
    return invoices


def _describe(e: Exception) -> str:
    return f"missing field {e}" if isinstance(e, KeyError) else str(e).splitlines()[0]
