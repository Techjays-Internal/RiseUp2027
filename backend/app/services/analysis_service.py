"""Deterministic analysis over the normalised daily table. The agent's tools call these."""

from __future__ import annotations

import pandas as pd

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _r(x: float, nd: int = 1) -> float:
    return round(float(x), nd)


def profile(df: pd.DataFrame, units: dict[str, str] | None = None) -> dict:
    units = units or {}
    start, end = df["date"].min(), df["date"].max()
    per_item = df.groupby("item")["quantity"]
    zero_days = df.assign(z=df["quantity"] == 0).groupby("item")["z"].sum()
    items = []
    for item, s in per_item:
        items.append(
            {
                "item": item,
                "unit": units.get(item),
                "total": _r(s.sum()),
                "daily_mean": _r(s.mean()),
                "daily_min": _r(s.min()),
                "daily_max": _r(s.max()),
                "zero_days": int(zero_days.get(item, 0)),
            }
        )
    items.sort(key=lambda r: r["total"], reverse=True)
    return {
        "start_date": start.strftime("%Y-%m-%d"),
        "end_date": end.strftime("%Y-%m-%d"),
        "days": int((end - start).days) + 1,
        "item_count": len(items),
        "has_waste_data": "wasted" in df.columns,
        "items": items,
    }


def trends(df: pd.DataFrame, target=None) -> dict:
    """Last 7 days vs the 7 before, and the average by weekday, per item.
    `target` = the date being planned for (default: the day after the data ends)."""
    end = df["date"].max()
    last7 = df[df["date"] > end - pd.Timedelta(days=7)]
    prev7 = df[(df["date"] <= end - pd.Timedelta(days=7)) & (df["date"] > end - pd.Timedelta(days=14))]
    wk = df.assign(wd=df["date"].dt.dayofweek)
    out = []
    for item in sorted(df["item"].unique()):
        a = last7.loc[last7["item"] == item, "quantity"].mean()
        b = prev7.loc[prev7["item"] == item, "quantity"].mean()
        change = None if not b else _r((a - b) / b * 100)
        by_wd = wk[wk["item"] == item].groupby("wd")["quantity"].mean()
        overall = by_wd.mean() or 1
        out.append(
            {
                "item": item,
                "last_7_day_avg": _r(a),
                "previous_7_day_avg": _r(b),
                "change_pct": change,
                "weekday_avg": {WEEKDAYS[i]: _r(v) for i, v in by_wd.items()},
                "busiest_weekday": WEEKDAYS[int(by_wd.idxmax())],
                "quietest_weekday": WEEKDAYS[int(by_wd.idxmin())],
                "weekday_swing_pct": _r((by_wd.max() - by_wd.min()) / overall * 100),
            }
        )
    target = pd.Timestamp(target) if target is not None else end + pd.Timedelta(days=1)
    return {
        "last_date": end.strftime("%Y-%m-%d"),
        "plan_date": target.strftime("%Y-%m-%d"),
        "plan_weekday": WEEKDAYS[target.dayofweek],
        "items": out,
    }


def resolve_item(df: pd.DataFrame, name: str) -> str | None:
    """Case-insensitive item lookup; falls back to a unique partial match."""
    items = {str(i).lower(): str(i) for i in df["item"].unique()}
    key = name.strip().lower()
    if key in items:
        return items[key]
    partial = [v for k, v in items.items() if key in k or k in key]
    return partial[0] if len(partial) == 1 else None


GROUPERS = {
    "day": lambda d: d["date"].dt.strftime("%Y-%m-%d"),
    "week": lambda d: d["date"].dt.to_period("W-SUN").dt.start_time.dt.strftime("week of %Y-%m-%d"),
    "month": lambda d: d["date"].dt.strftime("%Y-%m"),
    "weekday": lambda d: d["date"].dt.dayofweek.map(lambda i: WEEKDAYS[i]),
    "item": lambda d: d["item"],
}

MAX_QUERY_ROWS = 120


def query(
    df: pd.DataFrame,
    *,
    item: str | None,
    start_date: str | None,
    end_date: str | None,
    group_by: str,
    metric: str,
    field: str,
) -> dict:
    """Filter by item/date range, group, aggregate. Raises ValueError with a user-safe message."""
    column = "quantity" if field == "sold" else "wasted"
    if column not in df.columns:
        raise ValueError("This file has no waste data.")
    data = df
    if item:
        resolved = resolve_item(df, item)
        if resolved is None:
            raise ValueError(f"Unknown item '{item}'. Items: {', '.join(sorted(df['item'].unique()))}")
        data = data[data["item"] == resolved]
    if start_date:
        data = data[data["date"] >= pd.Timestamp(start_date)]
    if end_date:
        data = data[data["date"] <= pd.Timestamp(end_date)]
    if data.empty:
        raise ValueError("No rows match that item and date range.")

    if group_by == "item":
        # Rows are (item, day): metric over each item's days, e.g. mean = average per day.
        series = data.groupby("item")[column].agg(metric)
    else:
        # Total across the selected items per day first, so "mean" = average per day for the business.
        daily = data.groupby("date", as_index=False)[column].sum()
        series = daily.groupby(GROUPERS[group_by](daily))[column].agg(metric)
    if group_by == "weekday":
        series = series.reindex([d for d in WEEKDAYS if d in series.index])
    elif group_by == "item":
        series = series.sort_values(ascending=False)
    rows = [{"group": str(k), "value": _r(v)} for k, v in series.items()]
    return {
        "item": resolve_item(df, item) if item else "all items",
        "field": field,
        "metric": metric,
        "group_by": group_by,
        "date_range": [data["date"].min().strftime("%Y-%m-%d"), data["date"].max().strftime("%Y-%m-%d")],
        "rows": rows[:MAX_QUERY_ROWS],
        "truncated": len(rows) > MAX_QUERY_ROWS,
        "total": _r(data[column].sum()),
    }


def waste(df: pd.DataFrame) -> dict:
    if "wasted" not in df.columns:
        return {"available": False, "message": "The file has no wasted/leftover column."}
    end = df["date"].max()
    recent = df[df["date"] > end - pd.Timedelta(days=28)]
    out = []
    for item, g in recent.groupby("item"):
        made = g["quantity"].sum() + g["wasted"].sum()
        out.append(
            {
                "item": item,
                "wasted_last_28_days": _r(g["wasted"].sum()),
                "avg_wasted_per_day": _r(g["wasted"].mean()),
                "waste_rate_pct": _r(g["wasted"].sum() / made * 100) if made else 0.0,
                "days_with_waste": int((g["wasted"] > 0).sum()),
            }
        )
    out.sort(key=lambda r: r["waste_rate_pct"], reverse=True)
    return {"available": True, "window_days": 28, "items": out}


def series(df: pd.DataFrame, units: dict[str, str] | None = None) -> dict:
    """Daily sold (and wasted) per item on a shared date axis, for charts."""
    units = units or {}
    dates = sorted(df["date"].unique())
    sold = df.pivot_table(index="date", columns="item", values="quantity", aggfunc="sum").reindex(dates).fillna(0)
    wasted = None
    if "wasted" in df.columns:
        wasted = df.pivot_table(index="date", columns="item", values="wasted", aggfunc="sum").reindex(dates).fillna(0)
    order = sold.sum().sort_values(ascending=False).index  # best sellers first
    return {
        "dates": [pd.Timestamp(d).strftime("%Y-%m-%d") for d in dates],
        "items": [
            {
                "item": str(item),
                "unit": units.get(item),
                "sold": [round(float(v), 2) for v in sold[item]],
                "wasted": [round(float(v), 2) for v in wasted[item]] if wasted is not None else None,
            }
            for item in order
        ],
    }
