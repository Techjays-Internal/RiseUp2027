"""Unit tests for deterministic financial calculations."""

from datetime import date

import pytest

from tools.analytics import (
    build_series,
    cagr_pct,
    common_range,
    parse_iso_date,
    parse_mfapi_date,
    period_start,
    point_on_or_before,
    return_pct,
    summarize_period,
)

ROWS = [  # MFapi order: newest first
    ("10-01-2026", "120.0"),
    ("09-01-2026", "115.5"),
    ("06-01-2026", "110.0"),  # weekend gap before this
    ("05-01-2026", "100.0"),
    ("04-01-2026", "not-a-number"),
    ("bad-date", "99"),
    ("03-01-2026", "0"),
]


def series():
    return build_series(ROWS, parse_mfapi_date)


def test_build_series_sorts_and_skips_invalid_rows():
    s = series()
    assert [p.date for p in s] == [date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 9), date(2026, 1, 10)]
    assert s[0].raw == "100.0"


def test_return_and_cagr():
    assert return_pct(100, 112.345) == 12.35
    assert return_pct(100, 90) == -10.0
    assert cagr_pct(100, 121, 730) == 10.0
    assert cagr_pct(100, 110, 200) is None  # under a year: no CAGR


def test_point_on_or_before_uses_previous_trading_day():
    p = point_on_or_before(series(), date(2026, 1, 8))
    assert p.date == date(2026, 1, 6)
    assert point_on_or_before(series(), date(2026, 1, 1)) is None


def test_summarize_period_uses_nearest_points():
    stats = summarize_period(series(), date(2026, 1, 5), date(2026, 1, 9))
    assert stats["start_date"] == "2026-01-05"
    assert stats["end_date"] == "2026-01-09"
    assert stats["return_pct"] == 15.5
    assert stats["data_points"] == 3
    assert stats["high"] == "115.5" and stats["low"] == "100.0"
    assert stats["range_note"] is None
    assert stats["cagr_pct"] is None


def test_summarize_period_when_history_starts_late():
    stats = summarize_period(series(), date(2025, 1, 1), date(2026, 1, 10))
    assert stats["start_date"] == "2026-01-05"
    assert "History starts on 2026-01-05" in stats["range_note"]
    assert stats["return_pct"] == 20.0


def test_summarize_period_rejects_bad_ranges():
    with pytest.raises(ValueError):
        summarize_period(series(), date(2026, 1, 9), date(2026, 1, 5))
    with pytest.raises(ValueError):
        summarize_period([], date(2026, 1, 1), date(2026, 1, 9))
    with pytest.raises(ValueError):  # only one point in range
        summarize_period(series(), date(2027, 1, 1), date(2027, 6, 1))


def test_common_range():
    a = (date(2006, 1, 1), date(2026, 12, 2))
    b = (date(2024, 5, 1), date(2026, 12, 1))
    assert common_range([a, b]) == (date(2024, 5, 1), date(2026, 12, 1))
    assert common_range([(date(2020, 1, 1), date(2020, 2, 1)), (date(2021, 1, 1), date(2021, 2, 1))]) is None


def test_period_start_and_iso_parse():
    assert period_start(date(2026, 12, 2), "1y") == date(2025, 12, 2)
    assert parse_iso_date("2026-06-01") == date(2026, 6, 1)
    with pytest.raises(ValueError):
        parse_iso_date("01-06-2026")
