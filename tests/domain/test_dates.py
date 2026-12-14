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


# --- Week 1 feedback: day-only dates ("the 9th") resolve against the meeting date ---
@pytest.mark.parametrize("phrase, meeting, expected", [
    ("the 9th", date(2026, 12, 1), "2026-12-09"),
    ("by the 9th", date(2026, 12, 1), "2026-12-09"),
    ("on the 15th", date(2026, 12, 1), "2026-12-15"),
    ("the 1st", date(2026, 12, 1), "2026-12-01"),        # today counts
    ("the 3rd", date(2026, 12, 4), "2027-01-03"),        # already past: next month
    ("the 22nd", date(2026, 12, 1), "2026-12-22"),
    ("the 31st", date(2026, 11, 2), "2026-12-31"),       # November has no 31st
    ("the 30th", date(2027, 1, 31), "2027-03-30"),       # February has no 30th
    ("the 9th of December", date(2026, 12, 1), "2026-12-09"),
])
def test_day_only_dates(phrase, meeting, expected):
    assert resolve_date(phrase, meeting) == expected


@pytest.mark.parametrize("phrase", ["the 32nd", "the 0th", "9th", "the 9"])
def test_bad_or_bare_day_numbers_stay_unknown(phrase):
    assert resolve_date(phrase, date(2026, 12, 1)) == "unknown"
