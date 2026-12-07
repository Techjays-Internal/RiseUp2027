"""The kind of day an answer describes, for a picture and a short label.

Worked out in code from the corrected values and the forecast's wind, never by the model. The
data has no cloud cover, so dry days are not split into sunny and cloudy.
"""

from __future__ import annotations

from agent.output import DAY_KEYS, days_of

# Daily rain bands of the India Meteorological Department (mm).
LIGHT_RAIN_MM = 2.5
RAIN_MM = 15.6
HEAVY_RAIN_MM = 64.5
# Beaufort 6, "strong breeze", starts at 39 km/h.
STRONG_WIND_KMH = 40.0
HOT_C = 37.0
COOL_C = 20.0

LABELS = {
    "storm": "Storm: rain and strong wind",
    "heavy": "Heavy rain",
    "rain": "Rain",
    "light": "Light rain",
    "windy": "Dry and windy",
    "hot": "Hot and dry",
    "cool": "Cool and dry",
    "dry": "Dry",
}


def kind_of_day(tmax: float, tmin: float, precip: float, wind: float | None) -> str:
    """Pick the kind of day.

    Args:
        tmax: Corrected highest temperature, °C.
        tmin: Corrected lowest temperature, °C.
        precip: Corrected rain, mm.
        wind: The forecast's maximum wind, km/h, or None when unknown.

    Returns:
        One of the keys of `LABELS`.
    """
    windy = wind is not None and wind >= STRONG_WIND_KMH
    if precip >= RAIN_MM and windy:
        return "storm"
    if precip >= HEAVY_RAIN_MM:
        return "heavy"
    if precip >= RAIN_MM:
        return "rain"
    if precip >= LIGHT_RAIN_MM:
        return "light"
    if windy:
        return "windy"
    if tmax >= HOT_C:
        return "hot"
    if tmin <= COOL_C:
        return "cool"
    return "dry"


def sky_for(answer: dict, tool_forecast: dict | None) -> dict:
    """The `sky` part of an answer.

    Args:
        answer: One checked day of an answer (its corrected values are used).
        tool_forecast: The get_forecast result for that day, or None.

    Returns:
        `{"kind": ..., "label": ...}`.
    """
    corrected = answer["corrected"]
    wind = ((tool_forecast or {}).get("forecast") or {}).get("wind_max_kmh")
    kind = kind_of_day(corrected["tmax_c"], corrected["tmin_c"], corrected["precip_mm"], wind)
    return {"kind": kind, "label": LABELS[kind]}


def _tool_result(trace: list[dict] | None, name: str, day: str | None) -> dict | None:
    """The run's successful saved result of tool `name` for `day`, or None."""
    return next(
        (
            e.get("result")
            for e in trace or []
            if e.get("event") == "tool_call"
            and e.get("name") == name
            and not e.get("is_error")
            and (e.get("result") or {}).get("date") == day
        ),
        None,
    )


def _mm(value: float) -> str:
    return f"{value:g} mm"


def legend() -> list[dict]:
    """What each picture means, in the order a page should show them.

    Returns:
        One `{"kind", "label", "rule"}` per kind; the rules are built from the thresholds above.
    """
    rules = {
        "dry": f"Under {_mm(LIGHT_RAIN_MM)} of rain",
        "hot": f"Dry, high of {HOT_C:g} °C or more",
        "cool": f"Dry, low of {COOL_C:g} °C or less",
        "windy": f"Dry, wind of {STRONG_WIND_KMH:g} km/h or more",
        "light": f"{_mm(LIGHT_RAIN_MM)} to under {_mm(RAIN_MM)}",
        "rain": f"{_mm(RAIN_MM)} to under {_mm(HEAVY_RAIN_MM)}",
        "heavy": f"{_mm(HEAVY_RAIN_MM)} or more",
        "storm": f"{_mm(RAIN_MM)} or more with wind of {STRONG_WIND_KMH:g} km/h or more",
    }
    return [{"kind": kind, "label": LABELS[kind], "rule": rule} for kind, rule in rules.items()]


# Share of similar past days that turned out wet (2.5 mm or more) at which the chance of rain
# is called medium, and high.
MEDIUM_CHANCE = 0.3
HIGH_CHANCE = 0.6


def rain_chance(trace: list[dict] | None, day: str | None) -> dict | None:
    """The chance of rain for a day, from how many of its most similar past days were wet.

    The data has no rain probability, so this is the plain count behind it: of the k past
    days whose forecasts looked most like this one, how many had 2.5 mm or more. Worked out in
    code from the run's saved find_similar_days result, never by the model.

    Args:
        trace: The run's trace events.
        day: The answer's date, ISO format.

    Returns:
        `{"wet": n, "of": k, "level": "low" | "medium" | "high"}`, or None when the run has no
        similar-days result for that day.
    """
    found = _tool_result(trace, "find_similar_days", day)
    try:
        wet, of = (int(x) for x in found["rain_days_among_similar"].split("/"))
    except (TypeError, KeyError, ValueError, AttributeError):
        return None
    if of <= 0:
        return None
    share = wet / of
    level = "high" if share >= HIGH_CHANCE else "medium" if share >= MEDIUM_CHANCE else "low"
    return {"wet": wet, "of": of, "level": level}


def shown_answer(answer: dict | None, trace: list[dict] | None) -> dict | None:
    """A saved answer as the page shows it, one entry per day in `days`.

    Each day gets `sky`, and `rain_chance` when it is known. An answer saved before answers
    had `days` is shown as a one-day answer. What is worked
    out here comes from the run's saved tool results, never from the model.

    Args:
        answer: A saved answer, or None.
        trace: The run's saved trace events, or None.

    Returns:
        The answer in the days shape when its status is ok; other answers as they are.
    """
    if not answer or answer.get("status") != "ok":
        return answer
    days = []
    for day in days_of(answer):
        day = dict(day)
        if "sky" not in day:
            day["sky"] = sky_for(day, _tool_result(trace, "get_forecast", day.get("date")))
        if "rain_chance" not in day:
            chance = rain_chance(trace, day.get("date"))
            if chance:
                day["rain_chance"] = chance
        days.append(day)
    shown = {key: value for key, value in answer.items() if key not in DAY_KEYS}
    return {**shown, "days": days, "skipped": answer.get("skipped", [])}
