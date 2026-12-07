"""Deterministic reconciliation of books against GSTR-2B.

This is the part that decides statuses and amounts, so it is plain Python:
the same input always gives the same output, it is unit-tested against the
answer key, and no text in the data (such as a vendor name) can change it.

Matching runs in passes, from most to least certain:
  1. duplicate rows in books
  2. same GSTIN + same invoice number  -> compare tax heads, values, dates
  3. same GSTIN + same invoice number after normalising its format
  4. books GSTIN fails its checksum, but the invoice number exists in 2B
  5. whatever is left is ONLY_IN_BOOKS or ONLY_IN_2B
"""

import re
from collections import defaultdict
from decimal import Decimal

from gst_recon.data.gstin import is_valid_gstin
from gst_recon.data.models import Invoice, MatchResult, Status


def normalise_invoice_no(invoice_no: str) -> str:
    """'SGT/0457', 'sgt-457' and 'SGT 457' all become 'SGT457'."""
    tokens = re.findall(r"[A-Z]+|\d+", invoice_no.upper())
    return "".join(str(int(t)) if t.isdigit() else t for t in tokens)


def _compare(b: Invoice, g: Invoice, tolerance: Decimal, same_number: bool) -> MatchResult:
    """Compare one books row with one 2B record that refer to the same invoice."""
    refs = {"books_refs": [b.ref], "b2b_refs": [g.ref]}
    if bool(b.igst) != bool(g.igst):
        return MatchResult(
            status=Status.TAX_HEAD_MISMATCH,
            **refs,
            reason=(
                f"Books: IGST {b.igst}, CGST {b.cgst}, SGST {b.sgst}. 2B: IGST {g.igst}, CGST {g.cgst}, SGST {g.sgst}."
            ),
        )
    taxable_diff = g.taxable_value - b.taxable_value
    tax_diff = g.total_tax - b.total_tax
    if abs(taxable_diff) > tolerance or abs(tax_diff) > tolerance:
        return MatchResult(
            status=Status.VALUE_MISMATCH,
            **refs,
            reason=(
                f"Taxable value books {b.taxable_value} vs 2B {g.taxable_value} (diff {taxable_diff}); "
                f"tax books {b.total_tax} vs 2B {g.total_tax} (diff {tax_diff})."
            ),
        )
    if not same_number:
        return MatchResult(
            status=Status.PROBABLE_MATCH,
            **refs,
            reason=f"Invoice number differs in format: books '{b.invoice_no}', 2B '{g.invoice_no}'.",
        )
    if b.invoice_date != g.invoice_date:
        return MatchResult(
            status=Status.PROBABLE_MATCH,
            **refs,
            reason=f"Invoice date differs: books {b.invoice_date}, 2B {g.invoice_date}.",
        )
    return MatchResult(status=Status.MATCHED, **refs, reason="GSTIN, invoice number, date, tax heads and values agree.")


def reconcile(books: list[Invoice], b2b: list[Invoice], tolerance: Decimal = Decimal("0")) -> list[MatchResult]:
    """Match every books row and 2B record; each appears in exactly one result."""
    results: list[MatchResult] = []
    open_2b = {(g.gstin, g.invoice_no): g for g in b2b}

    # Pass 1: duplicates in books
    groups: dict[tuple, list[Invoice]] = defaultdict(list)
    for b in books:
        groups[(b.gstin, b.invoice_no)].append(b)
    singles = []
    for key, rows in groups.items():
        if len(rows) == 1:
            singles.append(rows[0])
            continue
        g = open_2b.pop(key, None)
        results.append(
            MatchResult(
                status=Status.DUPLICATE_IN_BOOKS,
                books_refs=sorted(r.ref for r in rows),
                b2b_refs=[g.ref] if g else [],
                reason=f"Invoice {rows[0].invoice_no} is recorded {len(rows)} times in books.",
            )
        )

    # Pass 2: exact GSTIN + invoice number
    unmatched = []
    for b in singles:
        g = open_2b.pop((b.gstin, b.invoice_no), None)
        results.append(_compare(b, g, tolerance, same_number=True)) if g else unmatched.append(b)

    # Pass 3: same GSTIN, invoice number equal after normalising its format
    by_normalised = {(g.gstin, normalise_invoice_no(g.invoice_no)): key for key, g in open_2b.items()}
    still_unmatched = []
    for b in unmatched:
        key = by_normalised.get((b.gstin, normalise_invoice_no(b.invoice_no)))
        if key in open_2b:
            results.append(_compare(b, open_2b.pop(key), tolerance, same_number=False))
        else:
            still_unmatched.append(b)

    # Pass 4: books GSTIN is invalid but the invoice number is in 2B; pass 5: leftovers
    by_number = {g.invoice_no: key for key, g in open_2b.items()}
    for b in still_unmatched:
        key = by_number.get(b.invoice_no)
        if not is_valid_gstin(b.gstin) and key in open_2b:
            g = open_2b.pop(key)
            results.append(
                MatchResult(
                    status=Status.GSTIN_MISMATCH,
                    books_refs=[b.ref],
                    b2b_refs=[g.ref],
                    reason=f"Books GSTIN {b.gstin} fails its checksum; 2B has the invoice under {g.gstin}.",
                )
            )
        else:
            results.append(
                MatchResult(
                    status=Status.ONLY_IN_BOOKS,
                    books_refs=[b.ref],
                    b2b_refs=[],
                    reason=f"Invoice {b.invoice_no} from {b.gstin} is in books but not in GSTR-2B.",
                )
            )
    for g in open_2b.values():
        results.append(
            MatchResult(
                status=Status.ONLY_IN_2B,
                books_refs=[],
                b2b_refs=[g.ref],
                reason=f"Invoice {g.invoice_no} from {g.gstin} is in GSTR-2B but not in books.",
            )
        )
    return results
