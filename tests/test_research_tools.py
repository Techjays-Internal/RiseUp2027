"""Unit tests for the history-aware fund tools (MFapi HTTP mocked via a fake MutualFundTools)."""

from datetime import date, timedelta

import pytest

from tools.research_tools import ResearchTools


def history(start: date, days: int, start_nav: float = 100.0, step: float = 0.1, name="Fund"):
    """MFapi-style body: newest first, DD-MM-YYYY dates, one row per calendar day."""
    rows = []
    for i in range(days):
        d = start + timedelta(days=i)
        rows.append({"date": d.strftime("%d-%m-%Y"), "nav": f"{start_nav + step * i:.4f}"})
    return {"meta": {"scheme_name": name, "fund_house": "Test AMC"}, "data": list(reversed(rows)), "status": "SUCCESS"}


class FakeMF:
    def __init__(self, bodies: dict):
        self.bodies = bodies
        self.calls = []

    def fetch_nav_history(self, code):
        self.calls.append(code)
        if code not in self.bodies:
            return None, {"ok": False, "error": {"type": "not_found", "message": f"No NAV data found for {code}."}}
        return self.bodies[code], None


OLD = history(date(2020, 1, 1), 2000, name="Old Fund")          # 2020-01-01 .. 2025-06-22
YOUNG = history(date(2024, 1, 1), 538, 10.0, 0.01, "Young Fund")  # 2024-01-01 .. 2025-06-21


@pytest.fixture
def tools(settings):
    return ResearchTools(settings, FakeMF({1: OLD, 2: YOUNG}))


def test_latest_nav_only(tools):
    result = tools.get_mutual_fund_nav(1)
    assert result["ok"] is True
    data = result["data"]
    assert data["latest_nav_date"] == "2025-06-22"
    assert data["latest_nav"] == "299.9000"
    assert data["history_available"] == {"first_date": "2020-01-01", "last_date": "2025-06-22"}
    assert "period" not in data


def test_period_return_computed_in_python(tools):
    data = tools.get_mutual_fund_nav(1, period="1y")["data"]["period"]
    assert data["end_date"] == "2025-06-22"
    assert data["start_date"] == "2024-06-22"
    start, end = float(data["start_nav"]), float(data["end_nav"])
    assert data["return_pct"] == round((end / start - 1) * 100, 2)
    assert data["cagr_pct"] == data["return_pct"]  # exactly 365 days
    assert data["range_note"] is None


def test_explicit_dates(tools):
    data = tools.get_mutual_fund_nav(1, start_date="2025-01-01", end_date="2025-03-01")["data"]["period"]
    assert (data["start_date"], data["end_date"]) == ("2025-01-01", "2025-03-01")
    assert data["cagr_pct"] is None  # under a year


def test_end_date_after_latest_is_clamped(tools):
    data = tools.get_mutual_fund_nav(1, start_date="2025-01-01", end_date="2030-01-01")["data"]["period"]
    assert data["end_date"] == "2025-06-22"


def test_short_history_adds_range_note(tools):
    data = tools.get_mutual_fund_nav(2, period="5y")["data"]["period"]
    assert data["start_date"] == "2024-01-01"
    assert "History starts on 2024-01-01" in data["range_note"]


@pytest.mark.parametrize("kwargs", [
    {"period": "1y", "start_date": "2025-01-01"},
    {"end_date": "2025-01-01"},
    {"start_date": "01-01-2025"},
    {"start_date": "2025-03-01", "end_date": "2025-01-01"},
])
def test_invalid_period_arguments(tools, kwargs):
    result = tools.get_mutual_fund_nav(1, **kwargs)
    assert result["error"]["type"] == "invalid_arguments"


def test_not_found_passes_through(tools):
    assert tools.get_mutual_fund_nav(999)["error"]["type"] == "not_found"


def test_compare_same_range(tools, settings):
    other = history(date(2020, 1, 1), 2000, 50.0, 0.05, "Other Fund")
    t = ResearchTools(settings, FakeMF({1: OLD, 3: other}))
    data = t.compare_mutual_funds([1, 3], period="1y")["data"]
    assert data["ranges_differ"] is False and data["note"] is None
    assert data["common_range"] == {"start_date": "2024-06-22", "end_date": "2025-06-22"}
    returns = {f["scheme_code"]: f["return_pct"] for f in data["funds"]}
    assert data["ranking_by_return"][0] == max(returns, key=returns.get)
    assert data["return_spread_pct_points"] == round(max(returns.values()) - min(returns.values()), 2)


def test_compare_aligns_to_common_range_when_histories_differ(tools):
    data = tools.compare_mutual_funds([1, 2], period="3y")["data"]
    assert data["ranges_differ"] is True
    assert data["common_range"] == {"start_date": "2024-01-01", "end_date": "2025-06-21"}
    assert all(f["start_date"] == "2024-01-01" and f["end_date"] == "2025-06-21" for f in data["funds"])
    assert "common range 2024-01-01 to 2025-06-21" in data["note"]


@pytest.mark.parametrize("codes,kwargs,error_type", [
    ([1], {"period": "1y"}, "invalid_arguments"),
    ([1, 1], {"period": "1y"}, "invalid_arguments"),
    ([1, 2], {}, "invalid_arguments"),
    ([1, 999], {"period": "1y"}, "not_found"),
])
def test_compare_errors(tools, codes, kwargs, error_type):
    result = tools.compare_mutual_funds(codes, **kwargs)
    assert result["ok"] is False and result["error"]["type"] == error_type


def test_compare_names_failing_scheme(tools):
    assert "Scheme 999" in tools.compare_mutual_funds([1, 999], period="1y")["error"]["message"]
