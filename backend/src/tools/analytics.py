"""Deterministic financial calculations (pure Python, no I/O).

The LLM never calculates returns. Tools call these functions and give the model
the computed numbers, so every figure in an answer can be traced to this code.

A "series" is a list of Point(date, value, raw) sorted by date ascending, where
`raw` is the value string exactly as the data provider returned it.
"""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, timedelta

# Calendar-day lengths used for relative periods ("last year" -> "1y").
PERIOD_DAYS = {"1w": 7, "1m": 30, "3m": 91, "6m": 182, "1y": 365, "3y": 1095, "5y": 1826}


@dataclass(frozen=True)
class Point:
    date: date
    value: float
    raw: str


def parse_iso_date(text: str) -> date:
    """Parse YYYY-MM-DD (raises ValueError)."""
    return datetime.strptime(text.strip(), "%Y-%m-%d").date()


def parse_mfapi_date(text: str) -> date:
    """Parse MFapi.in's DD-MM-YYYY (raises ValueError)."""
    return datetime.strptime(text.strip(), "%d-%m-%Y").date()


def build_series(rows: list[tuple[str, str]], date_parser) -> list[Point]:
    """Build an ascending series from (date_text, value_text) rows, skipping invalid rows.

    Non-numeric and non-positive values are skipped because a return cannot be
    calculated from them.
    """
    points = {}
    for date_text, value_text in rows:
        try:
            day = date_parser(date_text)
            value = float(value_text)
        except (TypeError, ValueError):
            continue
        if value > 0:
            points[day] = Point(day, value, str(value_text))
    return [points[d] for d in sorted(points)]


def point_on_or_before(series: list[Point], target: date) -> Point | None:
    index = bisect_right([p.date for p in series], target)
    return series[index - 1] if index > 0 else None


def point_on_or_after(series: list[Point], target: date) -> Point | None:
    for p in series:
        if p.date >= target:
            return p
    return None


def period_start(end: date, period: str) -> date:
    return end - timedelta(days=PERIOD_DAYS[period])


def return_pct(start_value: float, end_value: float) -> float:
    return round((end_value / start_value - 1) * 100, 2)


def cagr_pct(start_value: float, end_value: float, days: int) -> float | None:
    """Annualised return; only meaningful for periods of at least one year."""
    if days < 365:
        return None
    return round(((end_value / start_value) ** (365 / days) - 1) * 100, 2)


def summarize_period(series: list[Point], start: date, end: date) -> dict:
    """Return statistics for [start, end] using the nearest available data points.

    - end point: last value on or before `end`
    - start point: last value on or before `start`; if the history begins after
      `start`, the first available value is used and `range_note` explains it.
    Raises ValueError if the range has fewer than two usable points.
    """
    if not series:
        raise ValueError("No data available.")
    if start >= end:
        raise ValueError("Start date must be before end date.")

    end_point = point_on_or_before(series, end)
    start_point = point_on_or_before(series, start)
    range_note = None
    if start_point is None:
        start_point = point_on_or_after(series, start)
        if start_point is not None:
            range_note = (f"History starts on {start_point.date.isoformat()}, after the requested start "
                          f"{start.isoformat()}; the return covers the available period only.")
    if end_point is None or start_point is None or start_point.date >= end_point.date:
        raise ValueError(f"Not enough data between {start.isoformat()} and {end.isoformat()}.")

    days = (end_point.date - start_point.date).days
    in_range = [p for p in series if start_point.date <= p.date <= end_point.date]
    return {
        "start_date": start_point.date.isoformat(),
        "start_value": start_point.raw,
        "end_date": end_point.date.isoformat(),
        "end_value": end_point.raw,
        "days": days,
        "data_points": len(in_range),
        "return_pct": return_pct(start_point.value, end_point.value),
        "cagr_pct": cagr_pct(start_point.value, end_point.value, days),
        "high": max(in_range, key=lambda p: p.value).raw,
        "low": min(in_range, key=lambda p: p.value).raw,
        "range_note": range_note,
    }


def common_range(ranges: list[tuple[date, date]]) -> tuple[date, date] | None:
    """Overlap of several (first_date, last_date) ranges, or None if they do not overlap."""
    start = max(r[0] for r in ranges)
    end = min(r[1] for r in ranges)
    return (start, end) if start < end else None
