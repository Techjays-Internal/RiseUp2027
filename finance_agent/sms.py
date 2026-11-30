"""Deterministic parser for Indian bank transaction alerts.

Plain pattern matching, no model call: the amount in an alert is a fact and
should never depend on what a language model thinks it read.
"""
from __future__ import annotations

import re
from datetime import date

AMOUNT_RE = re.compile(r"(?:Rs\.?|INR|₹)\s*([\d,]+(?:\.\d{1,2})?)", re.I)
OTP_RE = re.compile(r"\bOTP\b|one[\s-]?time\s+password|verification\s+code", re.I)
DEBIT_RE = re.compile(r"\b(debited|spent|sent|paid|withdrawn|purchase)\b", re.I)
CREDIT_RE = re.compile(r"\b(credited|received|deposited|refund(?:ed)?)\b", re.I)
ACCOUNT_RE = re.compile(r"(?:A/c|AC|Acct|Card)(?:\s+(?:no\.?|ending))?\s*[Xx*]*(\d{3,4})\b", re.I)

# A merchant name ends at " on <date>", a reference number, or sentence punctuation.
_END = r"(?=\s+on\s+\d|\s+UPI\b|\s+Ref\b|\s+Avl\b|[.,;](?:\s|$)|$)"
_NOT_ACCOUNT = r"(?!(?:your\s+)?(?:A/c|AC\b|Acct|Card|account))"
DEBIT_MERCHANT_RES = [
    re.compile(rf"\bat\s+{_NOT_ACCOUNT}(.+?){_END}", re.I),
    re.compile(rf"\bto\s+{_NOT_ACCOUNT}(.+?){_END}", re.I),
]
CREDIT_MERCHANT_RES = [
    re.compile(rf"\bfrom\s+{_NOT_ACCOUNT}(.+?){_END}", re.I),
    re.compile(rf"\bby\s+{_NOT_ACCOUNT}(.+?){_END}", re.I),
]

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
DATE_RES = [
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})\b"), "dmy"),
    (re.compile(r"\b(\d{1,2})[-\s]?([A-Za-z]{3})[-\s]?(\d{2,4})\b"), "dMy"),
]


def _year(y: int) -> int:
    return y + 2000 if y < 100 else y


def find_date(text: str) -> str | None:
    for pattern, kind in DATE_RES:
        for m in pattern.finditer(text):
            try:
                if kind == "ymd":
                    d = date(int(m[1]), int(m[2]), int(m[3]))
                elif kind == "dmy":
                    d = date(_year(int(m[3])), int(m[2]), int(m[1]))
                else:
                    month = MONTHS.get(m[2].lower())
                    if not month:
                        continue
                    d = date(_year(int(m[3])), month, int(m[1]))
                return d.isoformat()
            except ValueError:
                continue
    return None


def _merchant(text: str, patterns) -> str | None:
    for pattern in patterns:
        m = pattern.search(text)
        if m:
            name = m.group(1).strip(" .-")
            if name and len(name) <= 40:
                return name
    return None


def is_otp(text: str) -> bool:
    return bool(OTP_RE.search(text))


def parse_bank_sms(text: str) -> dict:
    """Return {"ok": True, type, amount, merchant, date, account_tail} or {"ok": False, error}."""
    if not isinstance(text, str) or not text.strip():
        return {"ok": False, "error": "Empty message."}
    if is_otp(text):
        return {"ok": False, "error": "This is an OTP or verification message, not a completed "
                                      "transaction. Nothing should be recorded."}
    amount_match = AMOUNT_RE.search(text)
    if not amount_match:
        return {"ok": False, "error": "No rupee amount found, so this is not a transaction alert."}
    debit, credit = DEBIT_RE.search(text), CREDIT_RE.search(text)
    if not debit and not credit:
        return {"ok": False, "error": "No debit or credit wording found, so this is not a transaction alert."}
    # "Rs 500 debited from A/c XX and credited to merchant" is a debit: the first verb wins.
    if debit and (not credit or debit.start() < credit.start()):
        kind, merchant = "expense", _merchant(text, DEBIT_MERCHANT_RES)
    else:
        kind, merchant = "income", _merchant(text, CREDIT_MERCHANT_RES)
    amount = float(amount_match.group(1).replace(",", ""))
    if amount <= 0:
        return {"ok": False, "error": "Amount is zero."}
    account = ACCOUNT_RE.search(text)
    return {
        "ok": True,
        "type": kind,
        "amount": amount,
        "merchant": merchant,
        "date": find_date(text),
        "account_tail": account.group(1) if account else None,
    }
