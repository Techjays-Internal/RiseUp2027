"""Check that every amount in LLM-written text appears in the report data (propose, then verify by code).

An amount is any number written with paise, a thousands separator, a rupee sign, or a value of 100 or more.
Smaller bare integers ("3 invoices", "step 1") are counts, not money, and are not checked. Digits inside
invoice numbers, GSTINs and dates ("HYS/0024", "29AABCM...", "2026-10-28") are not amounts either.
A number passes if the same value occurs anywhere in the report; a rounded or summed figure the code did not
produce fails, which is the point: the model quotes amounts, it never computes them.
"""

import re
from decimal import Decimal

from gst_recon.report.build import to_json

_NUMBER = re.compile(r"(?<![\w/.\-])(₹|rs\.?\s?|inr\s?)?(\d[\d,]*(?:\.\d+)?)(?![\w/\-]|\.\d)", re.IGNORECASE)


def _value(digits: str) -> Decimal:
    return Decimal(digits.replace(",", ""))


def report_numbers(report: dict) -> set[Decimal]:
    return {_value(m) for m in re.findall(r"\d+(?:\.\d+)?", to_json(report))}


def unverified_amounts(text: str, report: dict) -> list[str]:
    """Amounts written in `text` that the report does not contain. Empty list = every amount checks out."""
    known = report_numbers(report)
    bad = []
    for m in _NUMBER.finditer(text):
        prefix, digits = m.group(1), m.group(2).rstrip(",")
        value = _value(digits)
        is_money = prefix or "." in digits or "," in digits or value >= 100
        if is_money and value not in known:
            bad.append(m.group(0).strip())
    return bad
