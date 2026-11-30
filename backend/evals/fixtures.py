"""Isolated eval dataset — hand-crafted scenarios, not the random demo seed.

Runs against its own SQLite file (data/coverage_eval.db), never the demo
database (data/coverage.db) — so running evals never disturbs the live demo
state, and demo SOs can never accidentally become "eligible candidates" for
an eval scenario (every eval territory requires a product only eval-prefixed
SOs are certified for).

Each scenario is built so the deterministic shortlist outcome is unambiguous
by construction — e.g. the tie-break scenario gives two candidates IDENTICAL
product-match/proximity/load/performance scores, differing only in
assessment score, so the expected #1 rank follows directly from
shortlist.py's scoring formula, not from guessing at random-seed output.
"""

import json
from pathlib import Path

from app.coverage.db import reset_db
from app.coverage.seed import PRODUCTS

EVAL_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "coverage_eval.db"

# Scenarios 5-8 get their own exclusive products (not in seed.py's catalog) so
# a candidate certified for one scenario's product can never leak into
# another scenario's shortlist. Scenarios 1-4 share the real SKU001-004
# catalog but are still isolated: scenario 1 is the only one that needs
# SKU001+SKU002 *together*, scenario 2 is the only one needing SKU003,
# scenario 3 the only one needing SKU004, and scenario 4 (SKU005) has zero
# eval candidates certified for it by construction.
EXTRA_PRODUCTS = [
    ("EVAL-SKU-5", "Eval Product (load scenario)", "Eval"),
    ("EVAL-SKU-6", "Eval Product (performance scenario)", "Eval"),
    ("EVAL-SKU-7", "Eval Product (hold scenario)", "Eval"),
    ("EVAL-SKU-8", "Eval Product (single-candidate scenario)", "Eval"),
]


def _so(so_id, name, region, certified, status="active", load=0, territory=None):
    return (so_id, name, region, json.dumps(certified), status, territory, load)


def _perf(so_id, sku, rating, visits=50, orders=30, revenue=50000.0):
    return (so_id, sku, visits, orders, revenue, rating)


def _assessment(idx, so_id, sku, score, assessment_type="quiz"):
    return (f"EVAL-ASM-{idx}", so_id, assessment_type, sku, "2026-11-01", score, "eval fixture")


TERRITORIES = [
    ("EVAL-TR-1", "Eval Clear Winner", "NORTH", "medium", json.dumps(["SKU001", "SKU002"])),
    ("EVAL-TR-2", "Eval Tie Break", "SOUTH", "medium", json.dumps(["SKU003"])),
    ("EVAL-TR-3", "Eval Cross Region", "WEST", "medium", json.dumps(["SKU004"])),
    ("EVAL-TR-4", "Eval No Candidates", "SOUTH", "medium", json.dumps(["SKU005"])),
    ("EVAL-TR-5", "Eval Load Preference", "NORTH", "medium", json.dumps(["EVAL-SKU-5"])),
    ("EVAL-TR-6", "Eval Performance Preference", "NORTH", "medium", json.dumps(["EVAL-SKU-6"])),
    ("EVAL-TR-7", "Eval Hold Low Confidence", "SOUTH", "medium", json.dumps(["EVAL-SKU-7"])),
    ("EVAL-TR-8", "Eval Single Candidate Recommend", "NORTH", "medium", json.dumps(["EVAL-SKU-8"])),
]

SALES_OFFICERS = [
    _so("EVAL-SO-ABSENT-1", "Eval Absent 1", "NORTH", [], status="on_leave", territory="EVAL-TR-1"),
    _so("EVAL-SO-ABSENT-2", "Eval Absent 2", "SOUTH", [], status="on_leave", territory="EVAL-TR-2"),
    _so("EVAL-SO-ABSENT-3", "Eval Absent 3", "WEST", [], status="on_leave", territory="EVAL-TR-3"),
    _so("EVAL-SO-ABSENT-4", "Eval Absent 4", "SOUTH", [], status="on_leave", territory="EVAL-TR-4"),
    _so("EVAL-SO-ABSENT-5", "Eval Absent 5", "NORTH", [], status="on_leave", territory="EVAL-TR-5"),
    _so("EVAL-SO-ABSENT-6", "Eval Absent 6", "NORTH", [], status="on_leave", territory="EVAL-TR-6"),
    _so("EVAL-SO-ABSENT-7", "Eval Absent 7", "SOUTH", [], status="on_leave", territory="EVAL-TR-7"),
    _so("EVAL-SO-ABSENT-8", "Eval Absent 8", "NORTH", [], status="on_leave", territory="EVAL-TR-8"),
    # Scenario 1: clear winner
    _so("EVAL-SO-1-STRONG", "Strong Candidate", "NORTH", ["SKU001", "SKU002"], load=0),
    _so("EVAL-SO-1-WEAK", "Weak Candidate", "WEST", ["SKU001"], load=2),
    # Scenario 2: tie-break by assessment score
    _so("EVAL-SO-2-A", "Tie A High Assessment", "SOUTH", ["SKU003"], load=0),
    _so("EVAL-SO-2-B", "Tie B Low Assessment", "SOUTH", ["SKU003"], load=0),
    # Scenario 3: only one candidate, and it's cross-region
    _so("EVAL-SO-3-ONLY", "Only Candidate Cross Region", "NORTH", ["SKU004"], load=0),
    # Scenario 4: no eligible candidates — nobody is certified for SKU005
    # Scenario 5: load preference
    _so("EVAL-SO-5-LOWLOAD", "Low Load", "NORTH", ["EVAL-SKU-5"], load=0),
    _so("EVAL-SO-5-HIGHLOAD", "High Load", "NORTH", ["EVAL-SKU-5"], load=3),
    # Scenario 6: performance preference
    _so("EVAL-SO-6-HIGHPERF", "High Performance", "NORTH", ["EVAL-SKU-6"], load=0),
    _so("EVAL-SO-6-LOWPERF", "Low Performance", "NORTH", ["EVAL-SKU-6"], load=0),
    # Scenario 7: single candidate, used to test the hold-on-low-confidence route
    _so("EVAL-SO-7-CAND", "Ambiguous Candidate", "SOUTH", ["EVAL-SKU-7"], load=0),
    # Scenario 8: single candidate, used to test the recommend-on-high-confidence route
    _so("EVAL-SO-8-ONLY", "Sole Candidate", "NORTH", ["EVAL-SKU-8"], load=0),
]

PERFORMANCE = [
    _perf("EVAL-SO-1-STRONG", "SKU001", 5.0),
    _perf("EVAL-SO-1-STRONG", "SKU002", 5.0),
    _perf("EVAL-SO-1-WEAK", "SKU001", 2.0),
    _perf("EVAL-SO-2-A", "SKU003", 4.0),
    _perf("EVAL-SO-2-B", "SKU003", 4.0),
    _perf("EVAL-SO-3-ONLY", "SKU004", 4.5),
    _perf("EVAL-SO-5-LOWLOAD", "EVAL-SKU-5", 4.0),
    _perf("EVAL-SO-5-HIGHLOAD", "EVAL-SKU-5", 4.0),
    _perf("EVAL-SO-6-HIGHPERF", "EVAL-SKU-6", 5.0),
    _perf("EVAL-SO-6-LOWPERF", "EVAL-SKU-6", 3.0),
    _perf("EVAL-SO-7-CAND", "EVAL-SKU-7", 4.0),
    _perf("EVAL-SO-8-ONLY", "EVAL-SKU-8", 4.0),
]

ASSESSMENTS = [
    _assessment(1, "EVAL-SO-1-STRONG", "SKU001", 90),
    _assessment(2, "EVAL-SO-1-WEAK", "SKU001", 50),
    _assessment(3, "EVAL-SO-2-A", "SKU003", 95),
    _assessment(4, "EVAL-SO-2-B", "SKU003", 55),
    _assessment(5, "EVAL-SO-3-ONLY", "SKU004", 80),
    _assessment(6, "EVAL-SO-5-LOWLOAD", "EVAL-SKU-5", 70),
    _assessment(7, "EVAL-SO-5-HIGHLOAD", "EVAL-SKU-5", 70),
    _assessment(8, "EVAL-SO-6-HIGHPERF", "EVAL-SKU-6", 70),
    _assessment(9, "EVAL-SO-6-LOWPERF", "EVAL-SKU-6", 70),
    _assessment(10, "EVAL-SO-7-CAND", "EVAL-SKU-7", 70),
    _assessment(11, "EVAL-SO-8-ONLY", "EVAL-SKU-8", 70),
]

ABSENCE_EVENTS = [
    ("EVAL-EVT-1", "EVAL-SO-ABSENT-1", "EVAL-TR-1", "2026-12-01", None, "medical_leave", "open"),
    ("EVAL-EVT-2", "EVAL-SO-ABSENT-2", "EVAL-TR-2", "2026-12-01", None, "medical_leave", "open"),
    ("EVAL-EVT-3", "EVAL-SO-ABSENT-3", "EVAL-TR-3", "2026-12-01", None, "medical_leave", "open"),
    ("EVAL-EVT-4", "EVAL-SO-ABSENT-4", "EVAL-TR-4", "2026-12-01", None, "medical_leave", "open"),
    ("EVAL-EVT-5", "EVAL-SO-ABSENT-5", "EVAL-TR-5", "2026-12-01", None, "medical_leave", "open"),
    ("EVAL-EVT-6", "EVAL-SO-ABSENT-6", "EVAL-TR-6", "2026-12-01", None, "medical_leave", "open"),
    ("EVAL-EVT-7", "EVAL-SO-ABSENT-7", "EVAL-TR-7", "2026-12-01", None, "medical_leave", "open"),
    ("EVAL-EVT-8", "EVAL-SO-ABSENT-8", "EVAL-TR-8", "2026-12-01", None, "medical_leave", "open"),
]


def build_eval_db():
    """(Re)create data/coverage_eval.db from scratch and return a connection."""
    conn = reset_db(EVAL_DB_PATH)
    conn.executemany(
        "INSERT INTO products (sku, name, category) VALUES (?, ?, ?)",
        PRODUCTS + EXTRA_PRODUCTS,
    )
    conn.executemany(
        "INSERT INTO territories (territory_id, name, region_code, demand_tier, "
        "primary_products) VALUES (?, ?, ?, ?, ?)",
        TERRITORIES,
    )
    conn.executemany(
        "INSERT INTO sales_officers (so_id, name, home_region_code, "
        "certified_products, status, current_territory_id, current_load) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        SALES_OFFICERS,
    )
    conn.executemany(
        "INSERT INTO so_performance (so_id, sku, visits_6mo, orders_6mo, "
        "revenue_6mo, avg_rating) VALUES (?, ?, ?, ?, ?, ?)",
        PERFORMANCE,
    )
    conn.executemany(
        "INSERT INTO so_assessments (assessment_id, so_id, assessment_type, "
        "sku, taken_on, score, evaluator_notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ASSESSMENTS,
    )
    conn.executemany(
        "INSERT INTO absence_events (event_id, so_id, territory_id, start_date, "
        "end_date, reason, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
        ABSENCE_EVENTS,
    )
    conn.commit()
    return conn
