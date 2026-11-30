"""GST domain helpers: GSTIN checksum, invoice-number normalisation, similarity features.

These are deterministic. They produce *evidence* for the agent; they never decide a category.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

# Characters that OCR and hurried typing commonly swap.
_OCR_MAP = str.maketrans({"O": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2"})


def gstin_check_char(first14: str) -> str:
    """Luhn mod-36 check character used by GSTINs (15th character)."""
    total = 0
    for i, ch in enumerate(first14):
        product = GSTIN_CHARS.index(ch) * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return GSTIN_CHARS[(36 - total % 36) % 36]


def make_gstin(state_code: str, pan: str, entity: str = "1") -> str:
    base = f"{state_code}{pan}{entity}Z"
    return base + gstin_check_char(base)


def gstin_valid(gstin: str) -> bool:
    return bool(GSTIN_RE.match(gstin)) and gstin_check_char(gstin[:14]) == gstin[14]


def gstin_relation(a: str, b: str) -> str:
    """How two GSTINs relate: same, same PAN (other registration), near-typo, or different."""
    if a == b:
        return "same"
    if len(a) == len(b) == 15 and a[2:12] == b[2:12]:
        return "same_pan_other_registration"
    if len(a) == len(b):
        diff = sum(x != y for x, y in zip(a, b))
        if diff <= 2:
            return f"differs_by_{diff}_char{'s' if diff > 1 else ''}"
    return "different"


def canon_invoice(no: str) -> str:
    """Upper-case, drop separators and leading zeros in each number group: 'inv/0042' -> 'INV42'."""
    parts = re.findall(r"[A-Z]+|\d+", no.upper())
    return "".join((p.lstrip("0") or "0") if p.isdigit() else p for p in parts)


def ocr_canon(no: str) -> str:
    return canon_invoice(no.upper().translate(_OCR_MAP))


def last_number(no: str) -> str | None:
    groups = re.findall(r"\d+", no)
    return groups[-1].lstrip("0") or "0" if groups else None


def invoice_features(a: str, b: str) -> dict:
    ca, cb = canon_invoice(a), canon_invoice(b)
    return {
        "inum_similarity": 1.0 if ca == cb else round(SequenceMatcher(None, ca, cb).ratio(), 2),
        "same_after_format_cleanup": ca == cb,
        "same_after_ocr_cleanup": ocr_canon(a) == ocr_canon(b),
        "same_serial_number": last_number(a) == last_number(b),
    }


def gst_split(taxable: float, rate: float, supplier_state: str, buyer_state: str) -> tuple[float, float, float]:
    """(igst, cgst, sgst) for a B2B purchase."""
    tax = round(taxable * rate / 100, 2)
    if supplier_state == buyer_state:
        half = round(tax / 2, 2)
        return 0.0, half, round(tax - half, 2)
    return tax, 0.0, 0.0


def inr(x: float) -> str:
    """Indian digit grouping: 1234567.5 -> '12,34,567.50'."""
    neg, x = x < 0, abs(round(x, 2))
    whole, frac = f"{x:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        whole = f"{head},{tail}"
    return f"{'-' if neg else ''}₹{whole}.{frac}"
