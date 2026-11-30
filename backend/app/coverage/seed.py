"""Seeded synthetic dataset for the Territory Coverage Agent.

Everything here is invented, not real distributor/SO data (see PRD.md §8).
Uses a fixed random seed and a fixed reference date so the same run always
produces byte-identical data — that reproducibility is what lets the golden
LLM fixture and offline pytest suite work (see tests/test_coverage_pipeline.py).
"""

import json
import random
from datetime import date, timedelta

from .db import get_connection, reset_db

SEED = 42
REFERENCE_DATE = date(2026, 12, 5)  # fixed "today" for deterministic date math

PRODUCTS = [
    ("SKU001", "Glow Soap Bar", "Personal Care"),
    ("SKU002", "Crystal Detergent Powder", "Home Care"),
    ("SKU003", "Silk Shampoo", "Personal Care"),
    ("SKU004", "Golden Crunch Biscuits", "Snacks & Foods"),
    ("SKU005", "Highland Tea", "Beverages"),
    ("SKU006", "Mint Fresh Toothpaste", "Personal Care"),
]

REGIONS = ["NORTH", "SOUTH", "WEST"]

TERRITORY_NAMES = {
    "NORTH": ["North Zone 1", "North Zone 2", "North Zone 3"],
    "SOUTH": ["South Zone 1", "South Zone 2", "South Zone 3"],
    "WEST": ["West Zone 1", "West Zone 2"],
}

# Real Indian region centres so a live Leaflet/OSM map shows outlets in
# plausible places. Outlets scatter within ~0.08 deg (~9 km) of these.
REGION_CENTRES = {
    "NORTH": (28.6139, 77.2090),  # Delhi
    "SOUTH": (12.9716, 77.5946),  # Bengaluru
    "WEST": (19.0760, 72.8777),   # Mumbai
}

OUTLET_TYPES = ["kirana", "chemist", "grocery", "wholesale"]
OUTLET_PREFIXES = ["Sri", "New", "Royal", "Shanti", "Gupta", "Krishna", "Metro", "Star", "Apna", "Lucky"]
OUTLET_SUFFIXES = ["Stores", "Mart", "Traders", "Provision", "Enterprises", "Kirana", "Agency", "Bazaar"]

DAYS_OF_WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
TIME_SLOTS = ["morning", "midday", "evening"]

DEMAND_TIERS = ["low", "medium", "high"]

FIRST_NAMES = [
    "Arjun", "Priya", "Rohit", "Ananya", "Vikram", "Sneha", "Karan", "Divya",
    "Rahul", "Meera", "Suresh", "Kavya", "Manoj", "Pooja", "Anil",
]
LAST_NAMES = [
    "Sharma", "Patel", "Reddy", "Iyer", "Nair", "Gupta", "Singh", "Rao",
    "Das", "Menon", "Verma", "Joshi", "Kulkarni", "Shetty", "Bose",
]

TRAINING_COURSES = [
    "Sales Fundamentals Refresher",
    "Objection Handling Workshop",
    "Territory Planning Basics",
    "{sku} Product Mastery",
    "Trade Scheme Compliance",
]

EVALUATOR_NOTE_BY_BAND = {
    "high": "Strong grasp of product positioning and pricing; ready for deployment.",
    "mid": "Solid fundamentals; needs reinforcement on upsell technique.",
    "low": "Gaps in product knowledge; recommend retraining before redeployment.",
}


def _score_band(score: float) -> str:
    if score >= 85:
        return "high"
    if score >= 70:
        return "mid"
    return "low"


def _iso(d: date) -> str:
    return d.isoformat()


DCR_WINDOW_DAYS = 90  # trailing 3 months — matches the product-fit view's window


def _generate_daily_reports(rng: random.Random, so_ids: list) -> list:
    """Synthetic Daily Call Reports (DCR) — the standard FMCG/pharma term for
    an SO's per-visit field log. Each row: units_given (sell-in, stock handed
    to the outlet) vs units_sold (sell-out, what the outlet actually sold
    through). Every (so_id, sku) pair gets a fixed "aptitude" — its typical
    sell-through rate — so some pairs read as consistently strong and others
    as consistently weak, which is what the product-fit view and the
    swap/train recommendation need to act on. 2-4 visit-days/week per pair,
    not literally daily, matching real field cadence.
    """
    rows = []
    report_counter = 0
    for so_id, _region, certified, home_territory_id in so_ids:
        # Each SO has a day + time slot they consistently sell better on (#8) —
        # a fixed, seeded preference that the day/time aggregation surfaces and
        # the recommender/roster then exploit.
        best_day = rng.choice(DAYS_OF_WEEK)
        best_slot = rng.choice(TIME_SLOTS)
        for sku in certified:
            aptitude = rng.uniform(0.25, 0.95)
            visit_days = sorted(
                rng.sample(range(1, DCR_WINDOW_DAYS + 1), k=rng.randint(24, 48))
            )
            for day_offset in visit_days:
                report_counter += 1
                visit_date = REFERENCE_DATE - timedelta(days=day_offset)
                dow = DAYS_OF_WEEK[visit_date.weekday()]
                slot = rng.choice(TIME_SLOTS)
                outlets_visited = rng.randint(3, 10)
                units_given = rng.randint(10, 60)
                noise = rng.uniform(-0.15, 0.15)
                # Boost sell-through on this SO's best day + slot.
                day_boost = 0.18 if dow == best_day else 0.0
                slot_boost = 0.12 if slot == best_slot else 0.0
                sell_through = max(0.05, min(1.0, aptitude + noise + day_boost + slot_boost))
                units_sold = round(units_given * sell_through)
                orders_booked = rng.randint(1, outlets_visited)
                revenue = round(units_sold * rng.uniform(80, 400), 2)
                rows.append(
                    (
                        f"DCR-{report_counter:05d}",
                        so_id,
                        home_territory_id,
                        sku,
                        _iso(visit_date),
                        dow,
                        slot,
                        outlets_visited,
                        units_given,
                        units_sold,
                        orders_booked,
                        revenue,
                    )
                )
    return rows


def _generate_outlets(rng: random.Random, territory_ids: list, so_ids: list) -> tuple[list, list]:
    """Synthetic outlets (shops) per territory, with coords clustered around
    the territory's region centre, plus each outlet's product mix."""
    skus = [p[0] for p in PRODUCTS]
    so_by_territory: dict[str, list[str]] = {}
    for so_id, _region, _certified, home_territory_id in so_ids:
        so_by_territory.setdefault(home_territory_id, []).append(so_id)

    outlet_rows = []
    product_rows = []
    outlet_counter = 0
    for territory_id, region in territory_ids:
        base_lat, base_lng = REGION_CENTRES[region]
        territory_sos = so_by_territory.get(territory_id) or [None]
        n_outlets = rng.randint(5, 9)
        for _ in range(n_outlets):
            outlet_counter += 1
            outlet_id = f"OUT-{outlet_counter:04d}"
            name = f"{rng.choice(OUTLET_PREFIXES)} {rng.choice(OUTLET_SUFFIXES)}"
            outlet_type = rng.choice(OUTLET_TYPES)
            lat = round(base_lat + rng.uniform(-0.08, 0.08), 5)
            lng = round(base_lng + rng.uniform(-0.08, 0.08), 5)
            assigned_so = rng.choice(territory_sos)
            footfall = rng.randint(60, 600)
            outlet_rows.append(
                (outlet_id, name, territory_id, outlet_type, lat, lng, assigned_so, footfall)
            )
            for sku in rng.sample(skus, k=rng.randint(2, 5)):
                product_rows.append((outlet_id, sku, rng.randint(20, 300)))
    return outlet_rows, product_rows


def seed() -> None:
    rng = random.Random(SEED)
    conn = reset_db()

    conn.executemany(
        "INSERT INTO products (sku, name, category) VALUES (?, ?, ?)", PRODUCTS
    )
    skus = [p[0] for p in PRODUCTS]

    territories = []
    territory_ids = []
    for region in REGIONS:
        for i, name in enumerate(TERRITORY_NAMES[region], start=1):
            territory_id = f"TR-{region[:2]}{i}"
            demand_tier = rng.choice(DEMAND_TIERS)
            primary_products = rng.sample(skus, k=rng.randint(2, 3))
            territories.append(
                (territory_id, name, region, demand_tier, json.dumps(primary_products))
            )
            territory_ids.append((territory_id, region))
    conn.executemany(
        "INSERT INTO territories (territory_id, name, region_code, demand_tier, "
        "primary_products) VALUES (?, ?, ?, ?, ?)",
        territories,
    )

    names = [f"{f} {l}" for f in FIRST_NAMES for l in LAST_NAMES]
    rng.shuffle(names)
    so_rows = []
    so_ids = []
    for i in range(15):
        so_id = f"SO-{i + 1:03d}"
        name = names[i]
        home_region = rng.choice(REGIONS)
        certified = rng.sample(skus, k=rng.randint(2, 4))
        status = "on_leave" if i in (3, 9) else "active"
        home_territory_id, _ = rng.choice(
            [t for t in territory_ids if t[1] == home_region]
        )
        current_load = rng.randint(0, 3)
        so_rows.append(
            (so_id, name, home_region, json.dumps(certified), status,
             home_territory_id, current_load)
        )
        so_ids.append((so_id, home_region, certified, home_territory_id))
    conn.executemany(
        "INSERT INTO sales_officers (so_id, name, home_region_code, "
        "certified_products, status, current_territory_id, current_load) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        so_rows,
    )

    perf_rows = []
    training_rows = []
    assessment_rows = []
    session_counter = 0
    assessment_counter = 0
    for so_id, _region, certified, _home_territory in so_ids:
        for sku in certified:
            visits = rng.randint(20, 120)
            orders = int(visits * rng.uniform(0.3, 0.8))
            revenue = round(orders * rng.uniform(800, 4000), 2)
            rating = round(rng.uniform(3.0, 5.0), 2)
            perf_rows.append((so_id, sku, visits, orders, revenue, rating))

        n_sessions = rng.randint(2, 5)
        for _ in range(n_sessions):
            session_counter += 1
            course_template = rng.choice(TRAINING_COURSES)
            sku_for_course = rng.choice(certified) if "{sku}" in course_template else None
            course = course_template.format(
                sku=next(p[1] for p in PRODUCTS if p[0] == sku_for_course)
            ) if sku_for_course else course_template
            days_ago = rng.randint(5, 180)
            score = round(rng.uniform(60, 98), 1)
            training_rows.append(
                (f"TRN-{session_counter:04d}", so_id, course, sku_for_course,
                 _iso(REFERENCE_DATE - timedelta(days=days_ago)), score)
            )

        n_assessments = rng.randint(1, 3)
        for _ in range(n_assessments):
            assessment_counter += 1
            assessment_type = rng.choice(["quiz", "field_interview"])
            sku_for_assessment = rng.choice(certified)
            score = round(rng.uniform(55, 97), 1)
            days_ago = rng.randint(5, 180)
            notes = EVALUATOR_NOTE_BY_BAND[_score_band(score)]
            assessment_rows.append(
                (f"ASM-{assessment_counter:04d}", so_id, assessment_type,
                 sku_for_assessment, _iso(REFERENCE_DATE - timedelta(days=days_ago)),
                 score, notes)
            )

    conn.executemany(
        "INSERT INTO so_performance (so_id, sku, visits_6mo, orders_6mo, "
        "revenue_6mo, avg_rating) VALUES (?, ?, ?, ?, ?, ?)",
        perf_rows,
    )
    conn.executemany(
        "INSERT INTO so_training_sessions (session_id, so_id, course, sku, "
        "completed_on, score) VALUES (?, ?, ?, ?, ?, ?)",
        training_rows,
    )
    conn.executemany(
        "INSERT INTO so_assessments (assessment_id, so_id, assessment_type, "
        "sku, taken_on, score, evaluator_notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        assessment_rows,
    )

    dcr_rows = _generate_daily_reports(rng, so_ids)
    conn.executemany(
        "INSERT INTO so_daily_reports (report_id, so_id, territory_id, sku, "
        "report_date, visit_day_of_week, visit_time_slot, outlets_visited, "
        "units_given, units_sold, orders_booked, revenue) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        dcr_rows,
    )

    outlet_rows, outlet_product_rows = _generate_outlets(rng, territory_ids, so_ids)
    conn.executemany(
        "INSERT INTO outlets (outlet_id, name, territory_id, outlet_type, lat, "
        "lng, assigned_so_id, monthly_footfall) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        outlet_rows,
    )
    conn.executemany(
        "INSERT INTO outlet_products (outlet_id, sku, units_per_month) VALUES (?, ?, ?)",
        outlet_product_rows,
    )

    absent_so_id, _region, _certified, home_territory_id = so_ids[3]  # SO-004, on_leave
    conn.execute(
        "INSERT INTO absence_events (event_id, so_id, territory_id, "
        "start_date, end_date, reason, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            "EVT-0001",
            absent_so_id,
            home_territory_id,
            _iso(REFERENCE_DATE - timedelta(days=1)),
            None,
            "medical_leave",
            "open",
        ),
    )

    conn.commit()
    conn.close()


def ensure_seeded() -> None:
    """Seed only if the DB is missing or empty — safe to call on every cold
    start / import. Used by both the FastAPI startup hook and the Vercel entry
    (api/index.py), since serverless ASGI adapters don't always fire startup
    events."""
    from .db import DB_PATH, get_connection

    try:
        if not DB_PATH.exists():
            seed()
            return
        conn = get_connection()
        try:
            n = conn.execute("SELECT COUNT(*) FROM sales_officers").fetchone()[0]
        finally:
            conn.close()
        if not n:
            seed()
    except Exception:
        seed()


if __name__ == "__main__":
    seed()
    print("Seeded data/coverage.db")
