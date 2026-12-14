"""Error statistics and similar-day search, shared by the tools and the baselines.

Error convention everywhere: error = forecast - actual. A positive tmax error means the
forecast was too warm, so the corrected value is forecast - expected error.
"""

from __future__ import annotations

import datetime as dt
import math
import statistics
from typing import Any

import numpy as np
from numpy.typing import ArrayLike

from agent.dataset import SCORED_VARS, VARS
from agent.store import DayRecord, Store, actual_cutoff, issued_on

FEATURES = ("tmax", "tmin", "precip", "wind", "rh", "doy_sin", "doy_cos")
RAIN_DAY_MM = 2.5


def day_vector(forecast: dict[str, float], day: dt.date) -> list[float]:
    """Numbers that describe a day as the forecast saw it, before standardising.

    Args:
        forecast: Forecast values keyed by variable (tmax, tmin, precip, wind, rh).
        day: The day the forecast is for; its day of year encodes the season.

    Returns:
        Seven numbers in the order of FEATURES: the five weather values (rain on a log
        scale) and the season as a sine and cosine pair.
    """
    angle = 2 * math.pi * (day.timetuple().tm_yday / 365.25)
    return [
        forecast["tmax"],
        forecast["tmin"],
        math.log1p(max(forecast["precip"], 0.0)),
        forecast["wind"],
        forecast["rh"],
        # season counts as much as the weather itself, so it gets 3x weight after scaling
        3 * math.sin(angle),
        3 * math.cos(angle),
    ]


def corrected_value(var: str, forecast: float, error: float) -> float:
    """The forecast with an expected error taken off; rain is never below 0.

    Args:
        var: The variable name; "precip" is floored at 0.
        forecast: The raw forecast value.
        error: The expected error (forecast - actual) to subtract.

    Returns:
        forecast - error, unrounded; for rain, at least 0.0.
    """
    value = forecast - error
    return max(value, 0.0) if var == "precip" else value


def errors_of(rec: DayRecord, lead: int) -> dict[str, float]:
    """Forecast error (forecast - actual) of one known day for every variable.

    Args:
        rec: A day whose actual values are known and that has a forecast at `lead`.
        lead: Lead time in days of the forecast to compare.

    Returns:
        The error per variable in VARS, rounded to 2 decimals.
    """
    f, a = rec.forecasts[lead], rec.actual
    return {v: round(f[v] - a[v], 2) for v in VARS}


def _stats(values: list[float]) -> dict[str, float]:
    """Mean error, median error and mean absolute error of a list of errors."""
    return {
        "mean_error": round(statistics.fmean(values), 2),
        "median_error": round(statistics.median(values), 2),
        "mae": round(statistics.fmean(abs(x) for x in values), 2),
    }


def recent_errors(
    store: Store, lead: int, as_of: dt.date, window_days: int = 30
) -> dict[str, Any]:
    """Bias of the last `window_days` known days, and of the same calendar month in past years.

    Args:
        store: Where the history is read from.
        lead: Lead time in days of the forecasts to check.
        as_of: The asking day; only outcomes known on it are used.
        window_days: How many days, counted back from the last known actual, make up the
            recent window.

    Returns:
        `{"n_days": 0}` when no outcome is known yet. Otherwise the error statistics of the
        recent window, of the same month in past years (when there are such days) and the
        bias-correction track record from `bias_track_record`.
    """
    history = store.history(lead, as_of)
    if not history:
        return {"n_days": 0}
    last_known = history[-1].date
    recent = [r for r in history if (last_known - r.date).days < window_days]
    month = (as_of + dt.timedelta(days=lead)).month
    same_month = [
        r for r in history if r.date.month == month and (last_known - r.date).days >= window_days
    ]
    out: dict[str, Any] = {
        "lead_days": lead,
        "window_days": window_days,
        "last_known_actual": last_known.isoformat(),
        "n_days": len(recent),
        "recent": {v: _stats([errors_of(r, lead)[v] for r in recent]) for v in SCORED_VARS},
    }
    if same_month:
        out["same_month_past_years"] = {
            "month": month,
            "n_days": len(same_month),
            **{v: _stats([errors_of(r, lead)[v] for r in same_month]) for v in SCORED_VARS},
        }
    out["track_record"] = bias_track_record(history, lead, window_days)
    return out


def bias_track_record(
    history: list[DayRecord], lead: int, window_days: int = 30, checked_days: int = 60
) -> dict[str, dict[str, Any]]:
    """Would subtracting the trailing bias have helped on the last `checked_days` known days?

    For each checked day D the bias uses only days whose actual was known when D was
    forecast (D - lead - ACTUAL_LAG_DAYS), so the check itself does not peek.

    Args:
        history: Known days, oldest first, each with a forecast at `lead`.
        lead: Lead time in days of the forecasts to check.
        window_days: Length of the trailing window the bias is taken from.
        checked_days: How many of the most recent known days are checked.

    Returns:
        Per variable (tmax, tmin, precip) with at least one checkable day: the number of
        days checked, the raw and bias-corrected MAE, and whether the correction helped.
    """
    out = {}
    checked = history[-checked_days:]
    for v in SCORED_VARS:
        raw_abs, corr_abs = [], []
        for rec in checked:
            cutoff = actual_cutoff(issued_on(rec.date, lead))
            window = [
                r for r in history if cutoff - dt.timedelta(days=window_days) < r.date <= cutoff
            ]
            if len(window) < 7:
                continue
            bias = statistics.fmean(errors_of(r, lead)[v] for r in window)
            fc, actual = rec.forecasts[lead][v], rec.actual[v]
            corrected = corrected_value(v, fc, bias)
            raw_abs.append(abs(fc - actual))
            corr_abs.append(abs(corrected - actual))
        if raw_abs:
            raw_mae, corr_mae = statistics.fmean(raw_abs), statistics.fmean(corr_abs)
            out[v] = {
                "days_checked": len(raw_abs),
                "raw_mae": round(raw_mae, 2),
                "bias_corrected_mae": round(corr_mae, 2),
                "correction_helped": corr_mae < raw_mae - 0.02,
            }
    return out


def similar_days(
    store: Store, day: dt.date, lead: int, as_of: dt.date, k: int = 10
) -> dict[str, Any]:
    """The k past days whose forecast looked most like this one, and how wrong it was then.

    A store with a `nearest` method (the database store) does the search itself; any other
    store is searched in memory.

    Args:
        store: Where the target forecast and the history are read from.
        day: The day being forecast.
        lead: Lead time in days of the forecast.
        as_of: The asking day; only outcomes known on it are searched.
        k: How many similar days to return.

    Returns:
        The target forecast, the k neighbours with their forecast, actual and error, and a
        summary of their errors. On failure, a dict with only an "error" message.
    """
    target = store.forecast(day, lead, as_of)
    if target is None:
        return {"error": f"no forecast for {day} at lead {lead} known on {as_of}"}
    if hasattr(store, "nearest"):  # database store: pgvector does the search
        found = store.nearest(day, lead, as_of, k)
        searched = store.count_known(lead, as_of)
    else:
        history = store.history(lead, as_of)
        found, searched = _nearest_in_memory(history, target, day, lead, k), len(history)
    if len(found) < k:
        return {"error": f"only {len(found)} past days with known outcomes; need at least {k}"}
    neighbours = []
    distances = []
    for rec, distance in found:
        distances.append(distance)
        neighbours.append(
            {
                "date": rec.date.isoformat(),
                "distance": round(float(distance), 3),
                "forecast": {v: rec.forecasts[lead][v] for v in SCORED_VARS},
                "actual": {v: rec.actual[v] for v in SCORED_VARS},
                "error": {v: errors_of(rec, lead)[v] for v in SCORED_VARS},
            }
        )
    errs = {v: [n["error"][v] for n in neighbours] for v in SCORED_VARS}
    rain_days = sum(1 for n in neighbours if n["actual"]["precip"] >= RAIN_DAY_MM)
    return {
        "date": day.isoformat(),
        "lead_days": lead,
        "forecast": {v: target[v] for v in VARS},
        "k": k,
        "searched_days": searched,
        "median_distance": round(float(np.median(distances)), 3),
        "summary": {v: _stats(errs[v]) for v in errs},
        "rain_days_among_similar": f"{rain_days}/{k}",
        "similar_days": neighbours,
    }


def day_matrix(history: list[DayRecord], lead: int) -> np.ndarray:
    """The day vectors of the history's forecasts at `lead`, one row per day.

    Args:
        history: Days with a forecast at `lead`.
        lead: Lead time in days of the forecasts to describe.

    Returns:
        A (days x features) array in the order of FEATURES, not yet standardised.
    """
    return np.array([day_vector(r.forecasts[lead], r.date) for r in history])


def mean_std(matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Mean and standard deviation of each column (feature) of a matrix of day vectors.

    Args:
        matrix: One day vector per row.

    Returns:
        The per-feature mean and standard deviation; a zero deviation is replaced by 1.0
        so that dividing by it is safe.
    """
    mean, std = matrix.mean(axis=0), matrix.std(axis=0)
    std[std == 0] = 1.0
    return mean, std


def standardise(vectors: ArrayLike, mean: ArrayLike, std: ArrayLike) -> np.ndarray:
    """Standardise day vectors with a given mean and standard deviation.

    Args:
        vectors: One day vector, or a matrix with one day vector per row.
        mean: Per-feature mean, as from `mean_std`.
        std: Per-feature standard deviation, as from `mean_std` (no zeros).

    Returns:
        (vectors - mean) / std, with the same shape as `vectors`.
    """
    return (np.asarray(vectors) - np.asarray(mean)) / np.asarray(std)


def _nearest_in_memory(
    history: list[DayRecord], target: dict[str, float], day: dt.date, lead: int, k: int
) -> list[tuple[DayRecord, float]]:
    """Standardise with the known history only, then Euclidean distance."""
    if len(history) < 2:
        return []
    matrix = day_matrix(history, lead)
    mean, std = mean_std(matrix)
    scaled = standardise(matrix, mean, std)
    query = standardise(day_vector(target, day), mean, std)
    dist = np.sqrt(((scaled - query) ** 2).sum(axis=1))
    return [(history[int(i)], float(dist[i])) for i in np.argsort(dist)[:k]]


# ---- deterministic baselines (no model), used by the evals for comparison ----


def baseline_corrections(
    store: Store, day: dt.date, lead: int, as_of: dt.date
) -> dict[str, dict[str, float]]:
    """Corrections made by fixed rules, for the evals to compare the agent against.

    Args:
        store: Where the forecast and the history are read from.
        day: The day being forecast.
        lead: Lead time in days of the forecast.
        as_of: The asking day.

    Returns:
        Empty when there is no forecast. Otherwise "raw" (the forecast itself), plus
        "recent_bias" (minus the recent mean error) and "analog" (minus the similar days'
        median error) when each has enough data. Rain is never below 0.
    """
    raw = store.forecast(day, lead, as_of)
    if raw is None:
        return {}
    out = {"raw": {v: raw[v] for v in SCORED_VARS}}
    rec = recent_errors(store, lead, as_of)
    if rec.get("n_days"):
        out["recent_bias"] = _corrected_all(raw, rec["recent"], "mean_error")
    sim = similar_days(store, day, lead, as_of)
    if "summary" in sim:
        out["analog"] = _corrected_all(raw, sim["summary"], "median_error")
    return out


def _corrected_all(
    raw: dict[str, float], error_stats: dict[str, dict[str, float]], stat: str
) -> dict[str, float]:
    """Every scored variable corrected by one error statistic, rounded to 2 decimals."""
    return {v: round(corrected_value(v, raw[v], error_stats[v][stat]), 2) for v in SCORED_VARS}
