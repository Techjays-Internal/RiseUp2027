"""Deterministic candidate shortlist for an absence event.

No LLM involved here. Filters by availability, scores by product-match +
proximity + load + performance, and uses training/assessment history as a
tie-break — not a primary signal, per WEEK1-PLAN.md §4.3.
"""

import json
import sqlite3

from .models import AbsenceEvent, Candidate, Territory

CORE_WEIGHTS = {
    "product_match": 0.40,
    "proximity": 0.25,
    "load": 0.15,
    "performance": 0.20,
}


def _load_event(conn: sqlite3.Connection, event_id: str) -> AbsenceEvent:
    row = conn.execute(
        "SELECT * FROM absence_events WHERE event_id = ?", (event_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"no absence event {event_id!r}")
    return AbsenceEvent(**dict(row))


def _load_territory(conn: sqlite3.Connection, territory_id: str) -> Territory:
    row = conn.execute(
        "SELECT * FROM territories WHERE territory_id = ?", (territory_id,)
    ).fetchone()
    data = dict(row)
    data["primary_products"] = json.loads(data["primary_products"])
    return Territory(**data)


def _candidate_rows(conn: sqlite3.Connection, exclude_so_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM sales_officers WHERE status = 'active' AND so_id != ?",
        (exclude_so_id,),
    ).fetchall()


def _performance_for(conn: sqlite3.Connection, so_id: str, skus: list[str]) -> dict:
    if not skus:
        return {}
    placeholders = ",".join("?" for _ in skus)
    rows = conn.execute(
        f"SELECT * FROM so_performance WHERE so_id = ? AND sku IN ({placeholders})",
        (so_id, *skus),
    ).fetchall()
    return {r["sku"]: dict(r) for r in rows}


def _recent_assessment(conn: sqlite3.Connection, so_id: str, skus: list[str]) -> dict | None:
    if not skus:
        return None
    placeholders = ",".join("?" for _ in skus)
    row = conn.execute(
        f"SELECT * FROM so_assessments WHERE so_id = ? AND sku IN ({placeholders}) "
        "ORDER BY taken_on DESC LIMIT 1",
        (so_id, *skus),
    ).fetchone()
    return dict(row) if row else None


def _recent_training(conn: sqlite3.Connection, so_id: str, skus: list[str]) -> dict | None:
    if not skus:
        return None
    placeholders = ",".join("?" for _ in skus)
    row = conn.execute(
        f"SELECT * FROM so_training_sessions WHERE so_id = ? AND sku IN ({placeholders}) "
        "ORDER BY completed_on DESC LIMIT 1",
        (so_id, *skus),
    ).fetchone()
    return dict(row) if row else None


def build_shortlist(
    conn: sqlite3.Connection, event_id: str, top_n: int = 5
) -> tuple[AbsenceEvent, Territory, list[Candidate]]:
    event = _load_event(conn, event_id)
    territory = _load_territory(conn, event.territory_id)
    needed = set(territory.primary_products)

    candidates: list[Candidate] = []
    for row in _candidate_rows(conn, exclude_so_id=event.so_id):
        certified = json.loads(row["certified_products"])
        matched_skus = [s for s in certified if s in needed]
        if not matched_skus:
            continue  # must be certified on at least one product this territory needs

        product_match_score = len(matched_skus) / len(needed) if needed else 0.0
        proximity_score = 1.0 if row["home_region_code"] == territory.region_code else 0.3
        load_score = 1.0 - (row["current_load"] / 3.0)

        perf = _performance_for(conn, row["so_id"], matched_skus)
        performance_score = (
            sum(p["avg_rating"] for p in perf.values()) / (5.0 * len(perf))
            if perf
            else 0.5
        )

        core_score = (
            CORE_WEIGHTS["product_match"] * product_match_score
            + CORE_WEIGHTS["proximity"] * proximity_score
            + CORE_WEIGHTS["load"] * load_score
            + CORE_WEIGHTS["performance"] * performance_score
        )

        assessment = _recent_assessment(conn, row["so_id"], matched_skus)
        training = _recent_training(conn, row["so_id"], matched_skus)
        training_assessment_score = (
            (assessment["score"] / 100.0) if assessment else 0.5
        )

        candidates.append(
            Candidate(
                so_id=row["so_id"],
                name=row["name"],
                home_region_code=row["home_region_code"],
                certified_products=certified,
                current_load=row["current_load"],
                product_match_score=product_match_score,
                proximity_score=proximity_score,
                load_score=load_score,
                performance_score=performance_score,
                training_assessment_score=training_assessment_score,
                core_score=core_score,
                performance_detail=perf,
                recent_assessment=assessment,
                recent_training=training,
            )
        )

    # Primary sort: rounded core_score (creates deliberate ties among close
    # candidates). Tie-break: training/assessment score, not a core signal.
    candidates.sort(
        key=lambda c: (round(c.core_score, 2), c.training_assessment_score),
        reverse=True,
    )
    return event, territory, candidates[:top_n]
