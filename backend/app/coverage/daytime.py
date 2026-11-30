"""Day/time performance signal (#8) — which day of week and time slot each SO
actually sells best on, aggregated from DCR. Read by the swap/keep recommender
(development.py) and the roster agent (roster.py), and shown on the SO profile.
"""

import sqlite3
from datetime import date, timedelta

WINDOW_DAYS = 90
DAYS_ORDER = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
SLOTS_ORDER = ["morning", "midday", "evening"]


def _sell_through(conn: sqlite3.Connection, so_id: str, cutoff: str, group_col: str) -> dict:
    rows = conn.execute(
        f"""
        SELECT {group_col} AS k,
               SUM(units_given) AS given, SUM(units_sold) AS sold, COUNT(*) AS n
        FROM so_daily_reports
        WHERE so_id = ? AND report_date >= ?
        GROUP BY {group_col}
        """,
        (so_id, cutoff),
    ).fetchall()
    return {
        r["k"]: {
            "sell_through": round(r["sold"] / r["given"], 3) if r["given"] else 0.0,
            "reports": r["n"],
        }
        for r in rows
    }


def so_daytime(conn: sqlite3.Connection, so_id: str, reference_date: date,
               window_days: int = WINDOW_DAYS) -> dict:
    cutoff = (reference_date - timedelta(days=window_days)).isoformat()
    by_day = _sell_through(conn, so_id, cutoff, "visit_day_of_week")
    by_slot = _sell_through(conn, so_id, cutoff, "visit_time_slot")

    def _best(d: dict) -> str | None:
        rated = [(k, v["sell_through"]) for k, v in d.items() if v["reports"] >= 2]
        return max(rated, key=lambda kv: kv[1])[0] if rated else None

    return {
        "so_id": so_id,
        "by_day": [
            {"day": d, **by_day[d]} for d in DAYS_ORDER if d in by_day
        ],
        "by_slot": [
            {"slot": s, **by_slot[s]} for s in SLOTS_ORDER if s in by_slot
        ],
        "best_day": _best(by_day),
        "best_slot": _best(by_slot),
    }


def daytime_summary_for_prompt(conn: sqlite3.Connection, so_id: str, reference_date: date) -> dict:
    """Compact form fed into the recommender / roster LLM prompts."""
    dt = so_daytime(conn, so_id, reference_date)
    return {
        "best_day": dt["best_day"],
        "best_slot": dt["best_slot"],
        "day_sell_through": {d["day"]: d["sell_through"] for d in dt["by_day"]},
    }
