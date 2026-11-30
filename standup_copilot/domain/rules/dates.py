"""Deterministic resolution of spoken due-date phrases."""
import re
from datetime import date, datetime, timedelta

import dateparser

_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday",
             "saturday", "sunday"]
_LEAD = re.compile(r"^(?:by|on|before)\s+")
_WEEKDAY = re.compile(r"^(?:(this|next)\s+)?(" + "|".join(_WEEKDAYS) + r")$")
_END_OF_WEEK = re.compile(r"^(?:end of (?:the )?week|eow)$")
_FRIDAY = 4
_AMBIGUOUS_NUMERIC = re.compile(r"^\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?$")
_QUOTES = "'\"\u2018\u2019\u201c\u201d"
_TRAILING_PUNCT = ".,;:!?"


def _iso(d: date) -> str:
    return d.isoformat()


def _weekday_date(kind: str | None, weekday: int, meeting: date) -> date:
    delta = (weekday - meeting.weekday()) % 7 or 7
    result = meeting + timedelta(days=delta)
    if kind == "next" and result.isocalendar()[:2] == meeting.isocalendar()[:2]:
        result += timedelta(days=7)
    return result


def _normalise(phrase: str) -> str:
    text = phrase.strip().strip(_QUOTES).rstrip(_TRAILING_PUNCT)
    return " ".join(text.lower().split())


def resolve_date(phrase: str, meeting_date: date) -> str:
    text = _LEAD.sub("", _normalise(phrase))
    if text in ("today", "eod"):
        return _iso(meeting_date)
    if text == "tomorrow":
        return _iso(meeting_date + timedelta(days=1))
    m = _WEEKDAY.match(text)
    if m:
        return _iso(_weekday_date(m.group(1), _WEEKDAYS.index(m.group(2)), meeting_date))
    if _END_OF_WEEK.match(text):
        return _iso(meeting_date + timedelta(days=(_FRIDAY - meeting_date.weekday()) % 7))
    if any(c.isdigit() for c in text) and not _AMBIGUOUS_NUMERIC.match(text):
        parsed = dateparser.parse(
            text,
            settings={
                "RELATIVE_BASE": datetime(meeting_date.year, meeting_date.month, meeting_date.day),
                "PREFER_DATES_FROM": "future",
                "REQUIRE_PARTS": ["day", "month"],
            },
        )
        if parsed and parsed.date() >= meeting_date:
            return _iso(parsed.date())
    return "unknown"
