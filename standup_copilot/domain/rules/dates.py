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
# Time-of-day words don't change the day: "end of day Monday" is Monday.
_TIME_PREFIX = re.compile(r"^(?:end of (?:the )?day|eod|close of business|cob|first thing)"
                          r"(?:\s+(?:on\s+)?|$)")
_TIME_SUFFIX = re.compile(r"\s+(?:morning|afternoon|evening|night|end of (?:the )?day|eod|cob)$")
_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_OFFSET = re.compile(
    r"^(?P<in>in\s+)?(?P<n>\d+|a|an|one|two|three|four|five|six)\s+(?P<unit>day|week)s?"
    r"(?P<from>\s+from\s+(?:today|now)|\s+today)?$")
_TRAILING_PUNCT = ".,;:!?"
# "the 9th": a day of the month with no month named
_DAY_ONLY = re.compile(r"^the (\d{1,2})(?:st|nd|rd|th)$")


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


def _strip_time_of_day(text: str) -> str:
    """'end of day monday' -> 'monday'; 'monday morning' -> 'monday';
    'end of day' alone -> 'today'."""
    stripped = _TIME_SUFFIX.sub("", _TIME_PREFIX.sub("", text, count=1)).strip()
    if stripped != text and not stripped:
        return "today"
    return stripped


def _offset(text: str, meeting_date: date) -> date | None:
    """'in two weeks', 'a week from today', 'three days from now' (needs 'in' or 'from')."""
    m = _OFFSET.match(text)
    if not m or not (m.group("in") or m.group("from")):
        return None
    n = int(m.group("n")) if m.group("n").isdigit() else _NUMBERS[m.group("n")]
    return meeting_date + timedelta(days=n * (7 if m.group("unit") == "week" else 1))


def _day_only(day: int, meeting_date: date) -> date | None:
    """The first date on or after the meeting that falls on ``day``: this month if it
    hasn't passed, otherwise the next month that has that day (no 31st in November)."""
    year, month = meeting_date.year, meeting_date.month
    for _ in range(13):
        try:
            candidate = date(year, month, day)
        except ValueError:  # this month is too short
            candidate = None
        if candidate is not None and candidate >= meeting_date:
            return candidate
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return None


def resolve_date(phrase: str, meeting_date: date) -> str:
    text = _strip_time_of_day(_LEAD.sub("", _normalise(phrase)))
    text = _LEAD.sub("", text)
    offset = _offset(text, meeting_date)
    if offset is not None:
        return _iso(offset)
    m = _DAY_ONLY.match(text)
    if m:
        day = int(m.group(1))
        found = _day_only(day, meeting_date) if 1 <= day <= 31 else None
        return _iso(found) if found else "unknown"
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
