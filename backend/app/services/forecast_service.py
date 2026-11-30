"""Demand forecasting per item.

TimesFM runs as its own service (timesfm-service/, see docker-compose.yml) and is
called over HTTP. The same-weekday baseline runs locally and is used when
FORECASTER=baseline or the TimesFM service is unavailable, so a job always
produces numbers.
"""

from __future__ import annotations

import logging

import httpx
import numpy as np
import pandas as pd

from app.core.config import settings
from app.schemas.forecast import ForecastResult, ItemForecast

log = logging.getLogger(__name__)

MAX_HISTORY_DAYS = 1024  # the service truncates to its own max context anyway


# ---- TimesFM service ----------------------------------------------------------


def _series(df: pd.DataFrame) -> dict[str, list[float]]:
    wide = df.pivot_table(index="date", columns="item", values="quantity", aggfunc="sum").sort_index()
    return {str(item): wide[item].tail(MAX_HISTORY_DAYS).astype(float).tolist() for item in wide.columns}


async def _timesfm_all(series: dict[str, list[float]], horizon: int) -> tuple[str, dict]:
    """Raw service call: model name and {item: {"quantiles": {"p10": [...horizon], ...}}}."""
    async with httpx.AsyncClient(base_url=settings.timesfm_url, timeout=settings.timesfm_timeout_s) as client:
        resp = await client.post("/forecast", json={"horizon": horizon, "series": series})
    if resp.status_code != 200:
        detail = resp.json().get("detail") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
        raise RuntimeError(f"TimesFM service returned {resp.status_code}: {detail}")
    body = resp.json()
    return body["model"], body["forecasts"]


def _step(f: dict, step: int) -> dict[str, float]:
    q = f["quantiles"]
    return {"low": q["p10"][step], "expected": q["p50"][step], "p70": q["p70"][step], "high": q["p90"][step]}


async def _timesfm(series: dict[str, list[float]], horizon: int) -> tuple[str, dict[str, dict[str, float]]]:
    model, forecasts = await _timesfm_all(series, horizon)
    step = horizon - 1  # the day we want (horizon=1 -> tomorrow)
    return model, {name: _step(f, step) for name, f in forecasts.items()}


async def timesfm_status() -> str:
    """ready | loading | error | offline - for the health endpoint."""
    try:
        async with httpx.AsyncClient(base_url=settings.timesfm_url, timeout=2) as client:
            return (await client.get("/health")).json().get("status", "error")
    except (httpx.HTTPError, ValueError):
        return "offline"


# ---- baseline -------------------------------------------------------------------


def _baseline(df: pd.DataFrame, target: pd.Timestamp) -> dict[str, dict[str, float]]:
    """Same-weekday history over the last 8 weeks, with empirical percentiles."""
    recent = df[df["date"] > df["date"].max() - pd.Timedelta(weeks=8)]
    same_wd = recent[recent["date"].dt.dayofweek == target.dayofweek]
    out = {}
    for item, g in recent.groupby("item"):
        vals = same_wd.loc[same_wd["item"] == item, "quantity"].to_numpy()
        if len(vals) < 3:
            vals = g["quantity"].to_numpy()
        out[str(item)] = {
            "low": np.percentile(vals, 10),
            "expected": np.median(vals),
            "p70": np.percentile(vals, 70),
            "high": np.percentile(vals, 90),
        }
    return out


# ---- public -------------------------------------------------------------------


async def forecast(df: pd.DataFrame, units: dict[str, str] | None = None, horizon: int = 1) -> ForecastResult:
    """Forecast `horizon` days after the last date in the data (horizon=1 -> tomorrow)."""
    units = units or {}
    last = df["date"].max()
    target = last + pd.Timedelta(days=horizon)
    model_name, fallback_reason = "baseline (same-weekday percentiles)", None

    if settings.forecaster == "timesfm":
        try:
            model_name, preds = await _timesfm(_series(df), horizon)
        except Exception as exc:  # service down, still loading, timeout, ...
            log.warning("TimesFM service unavailable, using baseline: %s", exc)
            fallback_reason = f"TimesFM unavailable: {type(exc).__name__}: {exc}"[:300]
            preds = _baseline(df, target)
    else:
        preds = _baseline(df, target)

    recent = df[df["date"] > last - pd.Timedelta(days=7)].groupby("item")["quantity"].mean()
    items = []
    for name, p in preds.items():
        low, exp, p70, high = (max(0.0, round(float(p[k]), 1)) for k in ("low", "expected", "p70", "high"))
        items.append(
            ItemForecast(
                item=name,
                unit=units.get(name),
                date=target.strftime("%Y-%m-%d"),
                expected=exp,
                low=min(low, exp),
                high=max(high, exp),
                p70=max(p70, exp),
                last_7_day_avg=round(float(recent.get(name, 0.0)), 1),
            )
        )
    items.sort(key=lambda f: f.expected, reverse=True)
    return ForecastResult(
        model=model_name, fallback_reason=fallback_reason, target_date=target.strftime("%Y-%m-%d"), items=items
    )


MAX_RANGE_HORIZON_DAYS = 120  # TimesFM service limit is 128


def _clean(p: dict[str, float]) -> dict[str, float]:
    low, exp, p70, high = (max(0.0, round(float(p[k]), 1)) for k in ("low", "expected", "p70", "high"))
    return {"expected": exp, "low": min(low, exp), "high": max(high, exp), "p70": max(p70, exp)}


async def forecast_range(df: pd.DataFrame, items: list[str], start: pd.Timestamp, end: pd.Timestamp) -> dict:
    """Daily forecasts for `items` from `start` to `end` (both after the last data day).

    Returns {"model", "fallback_reason", "days": {item: [{"date", **quantiles}]}}.
    One TimesFM call covers every day up to `end`; we keep the requested window.
    """
    last = df["date"].max()
    horizon = int((end - last).days)
    first_step = int((start - last).days) - 1
    if first_step < 0 or horizon > MAX_RANGE_HORIZON_DAYS:
        raise ValueError("forecast window must start after the last data day and end within 120 days of it")
    dates = pd.date_range(start, end, freq="D")
    sub = df[df["item"].isin(items)]
    model_name, fallback_reason = "baseline (same-weekday percentiles)", None
    days: dict[str, list[dict]] = {}

    if settings.forecaster == "timesfm":
        try:
            model_name, forecasts = await _timesfm_all(_series(sub), horizon)
            for name, f in forecasts.items():
                days[name] = [
                    {"date": d.strftime("%Y-%m-%d"), **_clean(_step(f, first_step + i))} for i, d in enumerate(dates)
                ]
        except Exception as exc:
            log.warning("TimesFM service unavailable, using baseline: %s", exc)
            fallback_reason = f"TimesFM unavailable: {type(exc).__name__}: {exc}"[:300]
            days = {}
    if not days:
        model_name = "baseline (same-weekday percentiles)"
        per_day = {d: _baseline(sub, d) for d in dates}
        for name in items:
            days[name] = [
                {"date": d.strftime("%Y-%m-%d"), **_clean(per_day[d][name])} for d in dates if name in per_day[d]
            ]
    return {"model": model_name, "fallback_reason": fallback_reason, "days": days}
