"""Small normalisation helpers shared by rule templates."""
from __future__ import annotations

import re
from datetime import date, datetime

_COMPANY_SUFFIXES = {
    "ltd", "llc", "inc", "pvt", "gmbh", "co", "corp", "limited",
    "corporation", "incorporated", "private", "plc", "llp", "bv", "sa", "ag",
}
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y")


def money(x: float | int | str | None) -> float:
    """Parse a money value ("$1,234.50", 1234.5) and round to 2dp."""
    if x is None:
        return 0.0
    if isinstance(x, str):
        cleaned = re.sub(r"[^0-9.\-]", "", x.strip())
        if cleaned in ("", "-", ".", "-."):
            raise ValueError(f"not a money value: {x!r}")
        return round(float(cleaned), 2)
    return round(float(x), 2)


def company(name: str | None) -> str:
    """Canonical company name: casefold, no punctuation, no legal suffixes."""
    if not name:
        return ""
    text = re.sub(r"[^\w\s]", " ", name.casefold())
    words = [w for w in text.split() if w not in _COMPANY_SUFFIXES]
    return " ".join(words)


# Lane separators: unicode arrows, ASCII arrows, hyphens/en/em dashes, slashes, " to ".
_LANE_SEP = re.compile(r"\s+TO\s+|=>|->|[→⇒➔➜➡‐-―\-_/>]")
# Equipment type aliases (after the size digits): 40HQ -> 40HC, 20DV/20DRY -> 20GP, bare 20 -> 20GP.
_EQUIPMENT_ALIASES = {
    "": "GP", "GP": "GP", "DV": "GP", "DC": "GP", "DRY": "GP", "STD": "GP", "DRYVAN": "GP",
    "STANDARD": "GP", "HC": "HC", "HQ": "HC", "HIGHCUBE": "HC",
}


def _lane(lane: str) -> str:
    text = _LANE_SEP.sub(" ", f" {(lane or '').upper()} ")
    return re.sub(r"[\W_]+", "", text)  # keeps accented letters


def _service(service: str) -> str:
    # Drop quotes / feet marks / spaces, then the word FT/FEET/FOOT after the size.
    s = re.sub(r"[^0-9A-Z]", "", (service or "").upper())
    m = re.fullmatch(r"(\d{2})(?:FEET|FOOT|FT)?([A-Z]*)", s)
    if not m:
        return s
    size, kind = m.groups()
    return size + _EQUIPMENT_ALIASES.get(kind, kind)


def lane_key(lane: str, service: str) -> str:
    """Canonical lane+service key, e.g. ("Chennai → Rotterdam", "40' HQ") -> "CHENNAIROTTERDAM|40HC".

    Handles arrows, dashes, " to " between ports, case, spacing, feet marks and common
    equipment aliases (HQ->HC, DV/DC/DRY/STD->GP, bare 20'/40' -> GP).
    """
    return f"{_lane(lane)}|{_service(service)}"


def invoice_no(number: str | None) -> str:
    """Canonical invoice number: casefold, alphanumerics only."""
    return re.sub(r"[^0-9a-z]", "", (number or "").casefold())


def parse_date(value: date | datetime | str) -> date:
    """Parse a date from a date/datetime or common string formats."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = value.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date: {value!r}")
