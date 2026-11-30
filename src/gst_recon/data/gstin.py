"""GSTIN construction and validation.

A GSTIN is 15 characters: 2-digit state code + 10-character PAN + entity number
+ the letter 'Z' + a check character. The check character is a base-36 checksum
over the first 14 characters, so a single typo almost always makes it invalid.
That lets the matcher detect a GSTIN typo with pure code, no LLM.
"""

import re

CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_PATTERN = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def checksum_char(first14: str) -> str:
    """Return the check character for the first 14 characters of a GSTIN."""
    total = 0
    for i, ch in enumerate(first14):
        product = CHARSET.index(ch) * (2 if i % 2 else 1)  # weights alternate 1, 2
        total += product // 36 + product % 36
    return CHARSET[(36 - total % 36) % 36]


def make_gstin(state_code: str, pan: str, entity: str = "1") -> str:
    """Build a valid GSTIN from its parts."""
    first14 = f"{state_code}{pan}{entity}Z"
    return first14 + checksum_char(first14)


def is_valid_gstin(gstin: str) -> bool:
    """True if the GSTIN has the right shape and a correct check character."""
    return bool(GSTIN_PATTERN.match(gstin)) and checksum_char(gstin[:14]) == gstin[14]
