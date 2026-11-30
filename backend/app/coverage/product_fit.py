"""SO x product performance view — aggregates Daily Call Reports (DCR) into
a trailing-window sell-through rate per SO per product, banded good/watch/poor.
This is the evidence base the swap-vs-train recommendation (development.py)
acts on; it's also useful on its own as the Territory Manager's "who's doing
well on what" view.
"""

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta

WINDOW_DAYS = 90  # trailing 3 months
GOOD_THRESHOLD = 0.70
WATCH_THRESHOLD = 0.40


@dataclass
class ProductFitRow:
    so_id: str
    so_name: str
    sku: str
    product_name: str
    units_given: int
    units_sold: int
    sell_through_rate: float
    band: str  # good | watch | poor
    report_count: int


def _band(rate: float) -> str:
    if rate >= GOOD_THRESHOLD:
        return "good"
    if rate >= WATCH_THRESHOLD:
        return "watch"
    return "poor"


def compute_product_fit(
    conn: sqlite3.Connection, reference_date: date, window_days: int = WINDOW_DAYS
) -> list[ProductFitRow]:
    cutoff = (reference_date - timedelta(days=window_days)).isoformat()
    rows = conn.execute(
        """
        SELECT d.so_id, s.name AS so_name, d.sku, p.name AS product_name,
               SUM(d.units_given) AS units_given, SUM(d.units_sold) AS units_sold,
               COUNT(*) AS report_count
        FROM so_daily_reports d
        JOIN sales_officers s ON s.so_id = d.so_id
        JOIN products p ON p.sku = d.sku
        WHERE d.report_date >= ?
        GROUP BY d.so_id, d.sku
        ORDER BY s.name, d.sku
        """,
        (cutoff,),
    ).fetchall()

    result = []
    for row in rows:
        given = row["units_given"]
        rate = round(row["units_sold"] / given, 3) if given else 0.0
        result.append(
            ProductFitRow(
                so_id=row["so_id"],
                so_name=row["so_name"],
                sku=row["sku"],
                product_name=row["product_name"],
                units_given=given,
                units_sold=row["units_sold"],
                sell_through_rate=rate,
                band=_band(rate),
                report_count=row["report_count"],
            )
        )
    return result


def weak_pairings(rows: list[ProductFitRow]) -> list[ProductFitRow]:
    """The pairings the swap-vs-train agent should actually look at."""
    return [r for r in rows if r.band == "poor"]


def to_dict(row: ProductFitRow) -> dict:
    return {
        "so_id": row.so_id,
        "so_name": row.so_name,
        "sku": row.sku,
        "product_name": row.product_name,
        "units_given": row.units_given,
        "units_sold": row.units_sold,
        "sell_through_rate": row.sell_through_rate,
        "band": row.band,
        "report_count": row.report_count,
    }
