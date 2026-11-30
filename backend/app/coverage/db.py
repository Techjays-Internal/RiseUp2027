"""SQLite schema + connection helper for the Territory Coverage Agent dataset."""

import os
import sqlite3
from pathlib import Path

# Path is env-overridable so stateless/serverless hosts (e.g. Vercel, where
# only /tmp is writable) can point it at a writable, ephemeral location. The
# dataset is synthetic + deterministically seeded, so an ephemeral DB that
# reseeds on cold start is fine for a demo (see app/main.py startup hook).
DB_PATH = Path(os.environ.get("COVERAGE_DB_PATH", str(
    Path(__file__).resolve().parent.parent.parent / "data" / "coverage.db"
)))

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS territories (
    territory_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    region_code TEXT NOT NULL,
    demand_tier TEXT NOT NULL,
    primary_products TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sales_officers (
    so_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    home_region_code TEXT NOT NULL,
    certified_products TEXT NOT NULL,
    status TEXT NOT NULL,
    current_territory_id TEXT,
    current_load INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (current_territory_id) REFERENCES territories(territory_id)
);

CREATE TABLE IF NOT EXISTS so_performance (
    so_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    visits_6mo INTEGER NOT NULL,
    orders_6mo INTEGER NOT NULL,
    revenue_6mo REAL NOT NULL,
    avg_rating REAL NOT NULL,
    PRIMARY KEY (so_id, sku),
    FOREIGN KEY (so_id) REFERENCES sales_officers(so_id),
    FOREIGN KEY (sku) REFERENCES products(sku)
);

CREATE TABLE IF NOT EXISTS so_training_sessions (
    session_id TEXT PRIMARY KEY,
    so_id TEXT NOT NULL,
    course TEXT NOT NULL,
    sku TEXT,
    completed_on TEXT NOT NULL,
    score REAL NOT NULL,
    FOREIGN KEY (so_id) REFERENCES sales_officers(so_id)
);

CREATE TABLE IF NOT EXISTS so_assessments (
    assessment_id TEXT PRIMARY KEY,
    so_id TEXT NOT NULL,
    assessment_type TEXT NOT NULL,
    sku TEXT,
    taken_on TEXT NOT NULL,
    score REAL NOT NULL,
    evaluator_notes TEXT NOT NULL,
    FOREIGN KEY (so_id) REFERENCES sales_officers(so_id)
);

CREATE TABLE IF NOT EXISTS absence_events (
    event_id TEXT PRIMARY KEY,
    so_id TEXT NOT NULL,
    territory_id TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    FOREIGN KEY (so_id) REFERENCES sales_officers(so_id),
    FOREIGN KEY (territory_id) REFERENCES territories(territory_id)
);

CREATE TABLE IF NOT EXISTS assignments (
    assignment_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    assigned_so_id TEXT,
    confidence REAL,
    rationale TEXT NOT NULL,
    hold_reason TEXT,
    shortlist_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (event_id) REFERENCES absence_events(event_id)
);

-- Daily Call Report (DCR): the standard FMCG/pharma field-force term for an
-- SO's per-day, per-outlet-visit log. units_given = sell-in (stock handed to
-- the outlet that day); units_sold = sell-out (what the outlet actually sold
-- through) — the gap between them is the sell-through signal the product-fit
-- view and the swap/train recommendation are built on.
-- visit_day_of_week / visit_time_slot: the day+time signal (#8) — which day
-- and slot an SO actually sells well on, used by the recommender and roster.
CREATE TABLE IF NOT EXISTS so_daily_reports (
    report_id TEXT PRIMARY KEY,
    so_id TEXT NOT NULL,
    territory_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    report_date TEXT NOT NULL,
    visit_day_of_week TEXT NOT NULL DEFAULT '',
    visit_time_slot TEXT NOT NULL DEFAULT '',
    outlets_visited INTEGER NOT NULL,
    units_given INTEGER NOT NULL,
    units_sold INTEGER NOT NULL,
    orders_booked INTEGER NOT NULL,
    revenue REAL NOT NULL,
    FOREIGN KEY (so_id) REFERENCES sales_officers(so_id),
    FOREIGN KEY (territory_id) REFERENCES territories(territory_id),
    FOREIGN KEY (sku) REFERENCES products(sku)
);

-- Outlets (shops) — the retail edge of the distribution chain. Coordinates are
-- synthetic, clustered around real Indian region centres so a live Leaflet/OSM
-- map shows them in plausible places (see FEATURE-PLAN-V2.md map decision).
CREATE TABLE IF NOT EXISTS outlets (
    outlet_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    territory_id TEXT NOT NULL,
    outlet_type TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    assigned_so_id TEXT,
    monthly_footfall INTEGER NOT NULL,
    FOREIGN KEY (territory_id) REFERENCES territories(territory_id),
    FOREIGN KEY (assigned_so_id) REFERENCES sales_officers(so_id)
);

-- What each shop takes from us (their product mix).
CREATE TABLE IF NOT EXISTS outlet_products (
    outlet_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    units_per_month INTEGER NOT NULL,
    PRIMARY KEY (outlet_id, sku),
    FOREIGN KEY (outlet_id) REFERENCES outlets(outlet_id),
    FOREIGN KEY (sku) REFERENCES products(sku)
);

CREATE TABLE IF NOT EXISTS training_programs (
    program_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    target_sku TEXT,
    target_skus TEXT NOT NULL DEFAULT '[]',  -- JSON list (multi-product, #6)
    source_documents TEXT NOT NULL,
    delivery_mode TEXT NOT NULL,
    curriculum TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (target_sku) REFERENCES products(sku)
);

CREATE TABLE IF NOT EXISTS course_assignments (
    assignment_id TEXT PRIMARY KEY,
    program_id TEXT NOT NULL,
    so_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'assigned',
    assigned_at TEXT NOT NULL,
    completed_at TEXT,
    score REAL,
    FOREIGN KEY (program_id) REFERENCES training_programs(program_id),
    FOREIGN KEY (so_id) REFERENCES sales_officers(so_id)
);
"""


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: each FastAPI request gets its own connection
    # (never shared across concurrent requests), but anyio's threadpool can
    # run a sync generator dependency's setup and its post-yield teardown on
    # two different worker threads — sqlite3's default thread-affinity check
    # rejects that as "created in thread X, used in thread Y" even though
    # it's safe here. WAL mode lets concurrent reads proceed without
    # blocking on a writer.
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def reset_db(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Drop and recreate every table — used by seed.py for a clean reseed."""
    conn = get_connection(db_path)
    conn.executescript(
        """
        DROP TABLE IF EXISTS course_assignments;
        DROP TABLE IF EXISTS training_programs;
        DROP TABLE IF EXISTS outlet_products;
        DROP TABLE IF EXISTS outlets;
        DROP TABLE IF EXISTS so_daily_reports;
        DROP TABLE IF EXISTS assignments;
        DROP TABLE IF EXISTS absence_events;
        DROP TABLE IF EXISTS so_assessments;
        DROP TABLE IF EXISTS so_training_sessions;
        DROP TABLE IF EXISTS so_performance;
        DROP TABLE IF EXISTS sales_officers;
        DROP TABLE IF EXISTS territories;
        DROP TABLE IF EXISTS products;
        """
    )
    init_db(conn)
    return conn
