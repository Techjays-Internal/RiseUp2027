"""Open-Meteo clients: observed history, past forecasts by lead time, and the live forecast.

All data is public. Open-Meteo data is licensed CC BY 4.0 (https://open-meteo.com/en/license).

Three endpoints are used:

- Archive API (ERA5 reanalysis blend): the "actual" weather for each past day.
- Previous Runs API: what the forecast said 1..N days before each hour, from about
  Jan 2024. Hourly values are folded into daily values per lead time here.
- Forecast API: today's forecast for the next days.
"""

from __future__ import annotations

import datetime as dt
import logging
import random
import time
from collections import defaultdict
from dataclasses import dataclass

import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

TIMEZONE = "Asia/Kolkata"
USER_AGENT = "riseup-weather-agent/0.1 (bootcamp project)"

CONNECT_TIMEOUT_S = 5
READ_TIMEOUT_S = 20
TRIES = 3
BACKOFF_S = 1.0  # the first wait; it doubles each try
DEADLINE_S = 45.0  # for one request, all tries and waits included
MIN_TRY_S = 10.0  # a try with less time left than this is not made

DAILY_VARS = {
    # our name: (archive / forecast daily variable)
    "tmax": "temperature_2m_max",
    "tmin": "temperature_2m_min",
    "precip": "precipitation_sum",
    "wind": "wind_speed_10m_max",
    "rh": "relative_humidity_2m_mean",
}
DAILY_PARAM = ",".join(DAILY_VARS.values())  # the `daily` query parameter

# hourly variable used to build each daily value from the Previous Runs API
HOURLY_FOR_DAILY = {
    "tmax": ("temperature_2m", "max"),
    "tmin": ("temperature_2m", "min"),
    "precip": ("precipitation", "sum"),
    "wind": ("wind_speed_10m", "max"),
    "rh": ("relative_humidity_2m", "mean"),
}


@dataclass(frozen=True)
class Location:
    """A named place, by latitude and longitude.

    Attributes:
        name: Display name.
        latitude: Degrees north.
        longitude: Degrees east.
    """

    name: str
    latitude: float
    longitude: float


CHENNAI = Location("Chennai", 13.0827, 80.2707)


log = logging.getLogger(__name__)


def _params(loc: Location, **fields: str | int) -> dict[str, str | int | float]:
    """Query parameters for one request: the place, the request's own fields, the time zone.

    Args:
        loc: The place.
        **fields: The request's own parameters, in the order they are sent.

    Returns:
        latitude, longitude, then `fields`, then timezone, in that order.
    """
    return {"latitude": loc.latitude, "longitude": loc.longitude, **fields, "timezone": TIMEZONE}


def _get(url: str, params: dict, tries: int = TRIES) -> dict:
    """GET a JSON endpoint, retrying failures that may pass.

    Waits about 1 s, then about 2 s, between tries, never after the last
    one, and stops when another try would not fit in DEADLINE_S.

    Args:
        url: The endpoint.
        params: Query parameters.
        tries: Most tries in all; at least 1.

    Returns:
        The JSON body.

    Raises:
        RuntimeError: No try succeeded.
    """
    deadline = time.monotonic() + DEADLINE_S
    last_error: Exception | None = None
    for attempt in range(1, tries + 1):
        read_s = min(READ_TIMEOUT_S, deadline - time.monotonic() - CONNECT_TIMEOUT_S)
        try:
            resp = requests.get(
                url,
                params=params,
                timeout=(CONNECT_TIMEOUT_S, read_s),
                headers={"User-Agent": USER_AGENT},
            )
            resp.raise_for_status()
            data = resp.json()
            log.debug("GET %s -> %s", url, resp.status_code)
            if data.get("error"):
                raise RuntimeError(f"Open-Meteo error: {data.get('reason')}")
            return data
        except (requests.RequestException, RuntimeError) as exc:
            last_error = exc
            log.warning("Open-Meteo try %d/%d failed: %s", attempt, tries, exc)
        # Jitter keeps many clients from retrying in step.
        wait = BACKOFF_S * 2 ** (attempt - 1) * random.uniform(0.75, 1.25)
        if attempt == tries or time.monotonic() + wait + MIN_TRY_S > deadline:
            break
        time.sleep(wait)
    log.error("Open-Meteo request to %s failed after %d tries", url, attempt)
    raise RuntimeError(f"Open-Meteo request failed after {attempt} tries: {last_error}")


def _daily_rows(data: dict) -> dict[str, dict[str, float | None]]:
    """Turn an Open-Meteo `daily` block into {date: {our variable: value}}."""
    daily = data["daily"]
    rows: dict[str, dict[str, float | None]] = {}
    for i, day in enumerate(daily["time"]):
        rows[day] = {ours: daily[theirs][i] for ours, theirs in DAILY_VARS.items()}
    return rows


def fetch_actuals(loc: Location, start: dt.date, end: dt.date) -> dict[str, dict]:
    """Observed daily weather (ERA5 archive) between start and end, inclusive.

    Args:
        loc: The place.
        start: First day.
        end: Last day.

    Returns:
        {date: {tmax, tmin, precip, wind, rh}}; a missing value is None.

    Raises:
        RuntimeError: The request still fails after the retries.
    """
    params = _params(
        loc, start_date=start.isoformat(), end_date=end.isoformat(), daily=DAILY_PARAM
    )
    return _daily_rows(_get(ARCHIVE_URL, params))


def fetch_live_forecast(loc: Location, days: int = 8) -> dict[str, dict]:
    """Today's forecast for the next `days` days (day 0 = today).

    Args:
        loc: The place.
        days: How many days, including today.

    Returns:
        {date: {tmax, tmin, precip, wind, rh}}; a missing value is None.

    Raises:
        RuntimeError: The request still fails after the retries.
    """
    params = _params(loc, forecast_days=days, daily=DAILY_PARAM)
    return _daily_rows(_get(FORECAST_URL, params))


def _aggregate(values: list[float], how: str) -> float | None:
    """Fold hourly values into one daily value (max, min, sum or mean); None if too few."""
    if len(values) < 20:  # need most of the 24 hours to trust a daily value
        return None
    if how == "max":
        return round(max(values), 2)
    if how == "min":
        return round(min(values), 2)
    if how == "sum":
        return round(sum(values), 2)
    return round(sum(values) / len(values), 2)


def fetch_past_forecasts(
    loc: Location, start: dt.date, end: dt.date, leads: tuple[int, ...] = (1, 2, 3, 4, 5)
) -> dict[int, dict[str, dict]]:
    """Past forecasts by lead time: {lead: {date: {tmax, tmin, precip, wind, rh}}}.

    Lead L for day D is built from the hourly `<var>_previous_dayL` values of day D,
    i.e. what the model said about D roughly L days earlier.

    Args:
        loc: The place.
        start: First day.
        end: Last day.
        leads: Lead times to fetch, in days.

    Returns:
        Per lead, the days that have every variable; a day with too few hours is left out.

    Raises:
        RuntimeError: A request still fails after the retries.
    """
    hourly_names = []
    for var, _ in HOURLY_FOR_DAILY.values():
        for lead in leads:
            hourly_names.append(f"{var}_previous_day{lead}")
    hourly_names = sorted(set(hourly_names))

    result: dict[int, dict[str, dict]] = {lead: {} for lead in leads}
    # one request per calendar year keeps responses small
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(dt.date(chunk_start.year, 12, 31), end)
        data = _get(
            PREVIOUS_RUNS_URL,
            _params(
                loc,
                start_date=chunk_start.isoformat(),
                end_date=chunk_end.isoformat(),
                hourly=",".join(hourly_names),
            ),
        )
        hourly = data["hourly"]
        times = hourly["time"]
        for lead in leads:
            buckets: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
            for ours, (var, _) in HOURLY_FOR_DAILY.items():
                series = hourly.get(f"{var}_previous_day{lead}", [])
                for t, value in zip(times, series, strict=False):
                    if value is not None:
                        buckets[t[:10]][ours].append(value)
            for day, per_var in buckets.items():
                row = {
                    ours: _aggregate(per_var.get(ours, []), how)
                    for ours, (_, how) in HOURLY_FOR_DAILY.items()
                }
                if all(v is not None for v in row.values()):
                    result[lead][day] = row
        chunk_start = chunk_end + dt.timedelta(days=1)
    return result
