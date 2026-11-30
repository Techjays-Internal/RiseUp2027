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
