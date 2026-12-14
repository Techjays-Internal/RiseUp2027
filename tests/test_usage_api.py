"""Usage API: period maths, source filter, paging and one call (in-memory SQLite)."""

import datetime as dt
import json
from zoneinfo import ZoneInfo

import pytest
from django.test import RequestFactory
from django.urls import resolve

from tests.test_usage import DB, db  # noqa: F401 (the in-memory SQLite fixture)
from weather import usage_views
from weather.models import LlmCall

IST = ZoneInfo("Asia/Kolkata")  # settings.TIME_ZONE: periods are cut in local time
WHEN = ["2026-01-15 23:00", "2026-01-16 00:30", "2026-01-31 23:59", "2026-02-01 00:01"]
WHEN += ["2026-03-31 12:00", "2026-04-01 12:00", "2027-01-01 00:10"]
GET = RequestFactory().get


@pytest.fixture
def rows(db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(usage_views, "DB", DB)
    for i, when in enumerate(WHEN):
        call = LlmCall(source="weather-agent", model="m", input_tokens=10, prompt=f"prompt {i}")
        call.created_at = dt.datetime.fromisoformat(when).replace(tzinfo=IST)
        call.output_tokens, call.est_cost_usd, call.latency_ms = i, 0.25, 100.0 * (i + 1)
        call.save(using=DB)
    LlmCall(source="healer:developer", model="m", input_tokens=7).save(using=DB)
    return db


def summary(**query):
    return json.loads(usage_views.summary(GET("/", query)).content)["rows"]


LABELS = {  # newest first; the first few of each period
    "day": ["2027-01-01", "2026-04-01", "2026-03-31", "2026-02-01", "2026-01-31"],
    "fortnight": ["2027-01-01..15", "2026-04-01..15", "2026-03-16..31", "2026-02-01..15"],
    "month": ["2027-01", "2026-04", "2026-03", "2026-02", "2026-01"],
    "quarter": ["2027-Q1", "2026-Q2", "2026-Q1"],
    "year": ["2027", "2026"],
}


@pytest.mark.parametrize("period", LABELS)
def test_summary_groups_by_period_newest_first(rows, period):
    got = [row["period_label"] for row in summary(period=period, source="weather-agent")]
    assert got[: len(LABELS[period])] == LABELS[period]


def test_summary_sums_fortnight_halves_at_15_16_and_month_end_and_filters_source(rows):
    got = {r["period_label"]: r for r in summary(period="fortnight", source="weather-agent")}
    first, second = got["2026-01-01..15"], got["2026-01-16..31"]
    assert (first["calls"], second["calls"], second["period_start"]) == (1, 2, "2026-01-16")
    assert (second["output_tokens"], second["mean_latency_ms"]) == (1 + 2, 250.0)  # 200, 300
    year = {r["period_label"]: r for r in summary(period="year", source="weather-agent")}
    assert (year["2026"]["calls"], year["2026"]["input_tokens"]) == (6, 60)
    assert year["2026"]["est_cost_usd"] == 1.5 and year["2026"]["period_start"] == "2026-01-01"
    healer = summary(period="year", source="healer:developer")
    assert [(r["calls"], r["input_tokens"]) for r in healer] == [(1, 7)]
    assert sum(r["calls"] for r in summary(period="year")) == 8
    assert usage_views.summary(GET("/", {"period": "week"})).status_code == 400


def test_calls_are_paged_and_filtered(rows, monkeypatch):
    monkeypatch.setattr(usage_views, "PAGE_SIZE", 2)
    query = {"source": "weather-agent", "from": "2026-01-16", "to": "2026-03-31"}
    one = json.loads(usage_views.calls(GET("/", query)).content)
    two = json.loads(usage_views.calls(GET("/", {**query, "page": 2})).content)
    assert [c["output_tokens"] for c in one["calls"] + two["calls"]] == [4, 3, 2, 1]
    assert (one["more"], two["more"], "prompt" in one["calls"][0]) == (True, False, False)
    bad = [usage_views.calls(GET("/", q)) for q in ({"page": "x"}, {"page": 0}, {"to": "1/2"})]
    assert [response.status_code for response in bad] == [400, 400, 400]


def test_one_call_has_its_full_text(rows):
    pk = rows.get(output_tokens=3).pk
    assert resolve(f"/api/usage/calls/{pk}").func is usage_views.call_detail  # URL wired
    assert json.loads(usage_views.call_detail(GET("/"), pk).content)["prompt"] == "prompt 3"
    assert usage_views.call_detail(GET("/"), 99999).status_code == 404
