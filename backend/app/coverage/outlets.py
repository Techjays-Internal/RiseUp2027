"""Outlet (shop) queries — territory roll-up for the report page, outlet
detail with product mix, and the map marker payload."""

import json
import sqlite3


def territory_report(conn: sqlite3.Connection, territory_id: str) -> dict:
    """Everything the territory report page needs: territory meta, every SO in
    the territory with coverage, and every outlet (for the map)."""
    territory = conn.execute(
        "SELECT * FROM territories WHERE territory_id = ?", (territory_id,)
    ).fetchone()
    if territory is None:
        raise ValueError(f"no territory {territory_id!r}")

    sos = conn.execute(
        """
        SELECT s.so_id, s.name, s.status, s.current_load, s.certified_products,
               COUNT(o.outlet_id) AS outlets_assigned
        FROM sales_officers s
        LEFT JOIN outlets o ON o.assigned_so_id = s.so_id AND o.territory_id = ?
        WHERE s.current_territory_id = ?
        GROUP BY s.so_id
        ORDER BY s.name
        """,
        (territory_id, territory_id),
    ).fetchall()

    outlets = conn.execute(
        """
        SELECT o.outlet_id, o.name, o.outlet_type, o.lat, o.lng, o.monthly_footfall,
               o.assigned_so_id, s.name AS assigned_so_name
        FROM outlets o
        LEFT JOIN sales_officers s ON s.so_id = o.assigned_so_id
        WHERE o.territory_id = ?
        ORDER BY o.name
        """,
        (territory_id,),
    ).fetchall()

    return {
        "territory_id": territory["territory_id"],
        "name": territory["name"],
        "region_code": territory["region_code"],
        "demand_tier": territory["demand_tier"],
        "primary_products": json.loads(territory["primary_products"]),
        "sales_officers": [
            {
                "so_id": r["so_id"],
                "name": r["name"],
                "status": r["status"],
                "current_load": r["current_load"],
                "certified_products": json.loads(r["certified_products"]),
                "outlets_assigned": r["outlets_assigned"],
            }
            for r in sos
        ],
        "outlets": [
            {
                "outlet_id": o["outlet_id"],
                "name": o["name"],
                "outlet_type": o["outlet_type"],
                "lat": o["lat"],
                "lng": o["lng"],
                "monthly_footfall": o["monthly_footfall"],
                "assigned_so_id": o["assigned_so_id"],
                "assigned_so_name": o["assigned_so_name"],
            }
            for o in outlets
        ],
    }


def outlet_detail(conn: sqlite3.Connection, outlet_id: str) -> dict:
    row = conn.execute(
        """
        SELECT o.*, s.name AS assigned_so_name, t.name AS territory_name,
               t.region_code
        FROM outlets o
        LEFT JOIN sales_officers s ON s.so_id = o.assigned_so_id
        JOIN territories t ON t.territory_id = o.territory_id
        WHERE o.outlet_id = ?
        """,
        (outlet_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"no outlet {outlet_id!r}")

    products = conn.execute(
        """
        SELECT op.sku, p.name AS product_name, p.category, op.units_per_month
        FROM outlet_products op
        JOIN products p ON p.sku = op.sku
        WHERE op.outlet_id = ?
        ORDER BY op.units_per_month DESC
        """,
        (outlet_id,),
    ).fetchall()

    return {
        "outlet_id": row["outlet_id"],
        "name": row["name"],
        "outlet_type": row["outlet_type"],
        "territory_id": row["territory_id"],
        "territory_name": row["territory_name"],
        "region_code": row["region_code"],
        "lat": row["lat"],
        "lng": row["lng"],
        "monthly_footfall": row["monthly_footfall"],
        "assigned_so_id": row["assigned_so_id"],
        "assigned_so_name": row["assigned_so_name"],
        "products": [
            {
                "sku": p["sku"],
                "product_name": p["product_name"],
                "category": p["category"],
                "units_per_month": p["units_per_month"],
            }
            for p in products
        ],
    }
