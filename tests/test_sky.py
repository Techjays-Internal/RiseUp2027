import pytest

from agent.sky import LABELS, kind_of_day, legend, rain_chance, shown_answer, sky_for


@pytest.mark.parametrize(
    ("tmax", "tmin", "precip", "wind", "kind"),
    [
        (31, 24, 0, 15, "dry"),
        (31, 24, 2.4, 15, "dry"),
        (31, 24, 2.5, 15, "light"),
        (31, 24, 15.6, 15, "rain"),
        (31, 24, 64.5, 15, "heavy"),
        (31, 24, 20, 40, "storm"),
        (31, 24, 70, 45, "storm"),
        (31, 24, 5, 45, "light"),
        (31, 24, 0, 40, "windy"),
        (37, 27, 0, 15, "hot"),
        (29, 20, 0, 15, "cool"),
        (31, 24, 20, None, "rain"),
    ],
)
def test_kind_of_day(tmax, tmin, precip, wind, kind):
    assert kind_of_day(tmax, tmin, precip, wind) == kind


def test_sky_uses_corrected_values_and_the_tool_wind():
    answer = {"corrected": {"tmax_c": 27.0, "tmin_c": 23.0, "precip_mm": 40.0}}
    forecast = {"forecast": {"wind_max_kmh": 55.0}}
    assert sky_for(answer, forecast) == {"kind": "storm", "label": LABELS["storm"]}
    assert sky_for(answer, None)["kind"] == "rain"


def test_legend_covers_every_kind_with_its_rule():
    rows = legend()
    assert [r["kind"] for r in rows] == [
        "dry",
        "hot",
        "cool",
        "windy",
        "light",
        "rain",
        "heavy",
        "storm",
    ]
    assert set(r["kind"] for r in rows) == set(LABELS)
    assert rows[5]["rule"] == "15.6 mm to under 64.5 mm"


def test_old_single_day_answer_is_shown_as_one_day_with_sky_from_the_trace():
    old = {
        "status": "ok",
        "location": "Chennai",
        "date": "2026-11-22",
        "corrected": {"tmax_c": 27, "tmin_c": 23, "precip_mm": 40},
    }
    trace = [
        {
            "event": "tool_call",
            "name": "get_forecast",
            "result": {"date": "2026-11-21", "forecast": {"wind_max_kmh": 10}},
        },
        {
            "event": "tool_call",
            "name": "get_forecast",
            "result": {"date": "2026-11-22", "forecast": {"wind_max_kmh": 55}},
        },
    ]
    shown = shown_answer(old, trace)
    assert shown["location"] == "Chennai" and shown["skipped"] == [] and "date" not in shown
    assert [d["date"] for d in shown["days"]] == ["2026-11-22"]
    assert shown["days"][0]["sky"]["kind"] == "storm"
    assert shown_answer(old, None)["days"][0]["sky"]["kind"] == "rain"
    assert "sky" not in old


def test_shown_answer_keeps_sky_already_worked_out():
    new = {
        "status": "ok",
        "days": [{"date": "2026-12-06", "sky": {"kind": "dry", "label": "Dry"}}],
        "skipped": [{"date": "2026-12-10", "reason": "not issued yet"}],
    }
    shown = shown_answer(new, [])
    assert shown["days"][0]["sky"]["kind"] == "dry" and shown["skipped"] == new["skipped"]
    assert shown_answer(None, []) is None


def _similar(day, rain_days, is_error=False):
    return {
        "event": "tool_call",
        "name": "find_similar_days",
        "is_error": is_error,
        "result": {"date": day, "rain_days_among_similar": rain_days},
    }


def test_rain_chance_counts_wet_similar_days():
    day = "2026-12-06"
    assert rain_chance([_similar(day, "2/10")], day) == {"wet": 2, "of": 10, "level": "low"}
    assert rain_chance([_similar(day, "3/10")], day)["level"] == "medium"
    assert rain_chance([_similar(day, "6/10")], day)["level"] == "high"


def test_rain_chance_is_none_without_a_usable_result():
    day = "2026-12-06"
    assert rain_chance(None, day) is None
    assert rain_chance([_similar("2026-12-07", "5/10")], day) is None
    assert rain_chance([_similar(day, "5/10", is_error=True)], day) is None
    assert rain_chance([_similar(day, "odd")], day) is None
    assert rain_chance([_similar(day, "0/0")], day) is None


def test_shown_answer_adds_sky_and_rain_chance_per_day():
    answer = {
        "status": "ok",
        "days": [
            {"date": "2026-12-06", "corrected": {"tmax_c": 30, "tmin_c": 24, "precip_mm": 0}},
            {"date": "2026-12-07", "corrected": {"tmax_c": 29, "tmin_c": 24, "precip_mm": 20}},
        ],
    }
    trace = [_similar("2026-12-06", "7/10"), _similar("2026-12-07", "1/10")]
    first, second = shown_answer(answer, trace)["days"]
    assert first["sky"]["kind"] == "dry" and first["rain_chance"]["level"] == "high"
    assert second["sky"]["kind"] == "rain" and second["rain_chance"]["level"] == "low"
    assert "rain_chance" not in shown_answer(answer, [])["days"][0]
    refused = {"status": "unsupported", "reason": "x"}
    assert shown_answer(refused, [_similar("2026-12-06", "7/10")]) is refused
