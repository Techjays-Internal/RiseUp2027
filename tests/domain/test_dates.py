from datetime import date

import pytest

from standup_copilot.domain.rules.dates import resolve_date

MEETING = date(2026, 12, 1)  # Tuesday


@pytest.mark.parametrize(
    "phrase,expected",
    [
        ("by Friday", "2026-12-04"),
        ("tomorrow", "2026-12-02"),
        ("EOD", "2026-12-01"),
        ("today", "2026-12-01"),
        ("end of week", "2026-12-04"),
        ("end of the week", "2026-12-04"),
        ("eow", "2026-12-04"),
        ("next Monday", "2026-12-07"),
        ("next Friday", "2026-12-11"),
        ("this Friday", "2026-12-04"),
        ("on Tuesday", "2026-12-08"),
        ("Dec 10", "2026-12-10"),
        ("10 Dec", "2026-12-10"),
        ("2026-12-10", "2026-12-10"),
        ("3 days ago", "unknown"),
        ("10/12", "unknown"),
        ("soon", "unknown"),
        ("end of sprint", "unknown"),
        ("next week", "unknown"),
        ("by Friday.", "2026-12-04"),
        ("Thursday,", "2026-12-03"),
        ("'tomorrow'", "2026-12-02"),
        ("EOD!", "2026-12-01"),
        ("soon.", "unknown"),
        ("  by   Friday  ", "2026-12-04"),
    ],
)
def test_resolve_date(phrase, expected):
    assert resolve_date(phrase, MEETING) == expected


# --- Week 2: phrases the h05 held-out case exposed (the tool said "unknown") ---
FRI = date(2026, 12, 4)


@pytest.mark.parametrize("phrase, expected", [
    ("end of day Monday", "2026-12-07"),
    ("by end of day Monday", "2026-12-07"),
    ("EOD Monday", "2026-12-07"),
    ("Monday morning", "2026-12-07"),
    ("Monday afternoon", "2026-12-07"),
    ("first thing Monday", "2026-12-07"),
    ("Wednesday end of day", "2026-12-09"),
    ("end of day", "2026-12-04"),
    ("end of day today", "2026-12-04"),
    ("tomorrow morning", "2026-12-05"),
    ("a week from today", "2026-12-11"),
    ("one week from today", "2026-12-11"),
    ("a week today", "2026-12-11"),
    ("in a week", "2026-12-11"),
    ("in two weeks", "2026-12-18"),
    ("in 3 days", "2026-12-07"),
    ("two days from now", "2026-12-06"),
])
def test_time_of_day_words_and_offsets(phrase, expected):
    assert resolve_date(phrase, FRI) == expected


@pytest.mark.parametrize("phrase", ["sometime next sprint", "in a while", "in a few weeks",
                                    "morning", "a week from monday-ish"])
def test_still_unknown(phrase):
    assert resolve_date(phrase, FRI) == "unknown"
