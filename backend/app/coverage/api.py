"""FastAPI router for the Territory Coverage Agent. Mounted under /api in main.py."""

import json
import sqlite3
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .auth import CurrentUser, MANAGER_ID, MANAGER_NAME, get_current_user, require_manager, require_self_or_manager
from .db import get_connection
from .daytime import so_daytime
from .development import run_development_agent
from .graph import run_coverage_agent
from .outlets import outlet_detail, territory_report
from .roster import run_roster_agent
from .product_fit import compute_product_fit, to_dict as product_fit_to_dict
from .report import load_cached_report
from .roleplay import Scenario, roleplay_turn, score_drill
from .seed import REFERENCE_DATE
from . import training as training_module

router = APIRouter(prefix="/api/coverage", tags=["coverage"])


def get_conn():
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


@router.get("/demo-users")
def demo_users(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    sos = conn.execute(
        "SELECT so_id, name, status FROM sales_officers ORDER BY so_id"
    ).fetchall()
    return {
        "manager": {"user_id": MANAGER_ID, "name": MANAGER_NAME},
        "sales_officers": [dict(r) for r in sos],
    }


@router.get("/so/{so_id}/profile")
def so_profile(
    so_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_self_or_manager(user, so_id)

    so_row = conn.execute(
        "SELECT * FROM sales_officers WHERE so_id = ?", (so_id,)
    ).fetchone()
    if so_row is None:
        raise HTTPException(status_code=404, detail="SO not found")

    certified = json.loads(so_row["certified_products"])
    placeholders = ",".join("?" for _ in certified) or "''"
    performance = conn.execute(
        f"SELECT p.sku, pr.name AS product_name, p.visits_6mo, p.orders_6mo, "
        f"p.revenue_6mo, p.avg_rating FROM so_performance p "
        f"JOIN products pr ON pr.sku = p.sku "
        f"WHERE p.so_id = ? AND p.sku IN ({placeholders})",
        (so_id, *certified),
    ).fetchall()
    training = conn.execute(
        "SELECT * FROM so_training_sessions WHERE so_id = ? ORDER BY completed_on DESC",
        (so_id,),
    ).fetchall()
    assessments = conn.execute(
        "SELECT * FROM so_assessments WHERE so_id = ? ORDER BY taken_on DESC", (so_id,)
    ).fetchall()

    return {
        "so_id": so_row["so_id"],
        "name": so_row["name"],
        "home_region_code": so_row["home_region_code"],
        "status": so_row["status"],
        "current_load": so_row["current_load"],
        "certified_products": certified,
        "performance": [dict(r) for r in performance],
        "training_sessions": [dict(r) for r in training],
        "assessments": [dict(r) for r in assessments],
        "daytime": so_daytime(conn, so_id, REFERENCE_DATE),
    }


@router.get("/manager/events")
def list_events(
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> list[dict]:
    require_manager(user)
    rows = conn.execute(
        "SELECT e.*, s.name AS so_name, t.name AS territory_name "
        "FROM absence_events e "
        "JOIN sales_officers s ON s.so_id = e.so_id "
        "JOIN territories t ON t.territory_id = e.territory_id "
        "ORDER BY e.start_date DESC"
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/manager/events/{event_id}/recommendation")
def get_recommendation(
    event_id: str,
    refresh: bool = False,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_manager(user)
    if not refresh:
        cached = load_cached_report(conn, event_id)
        if cached is not None:
            return cached
    try:
        return run_coverage_agent(conn, event_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/manager/events/{event_id}/approve")
def approve_event(
    event_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_manager(user)
    cached = load_cached_report(conn, event_id)
    if cached is None or cached["decision"] != "recommend":
        raise HTTPException(
            status_code=400, detail="no active recommendation to approve for this event"
        )
    conn.execute(
        "UPDATE absence_events SET status = 'resolved', end_date = ? WHERE event_id = ?",
        (datetime.now(timezone.utc).date().isoformat(), event_id),
    )
    conn.commit()
    return {**cached, "event_status": "resolved"}


@router.post("/manager/events/{event_id}/override")
def override_event(
    event_id: str,
    so_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_manager(user)
    event_row = conn.execute(
        "SELECT * FROM absence_events WHERE event_id = ?", (event_id,)
    ).fetchone()
    if event_row is None:
        raise HTTPException(status_code=404, detail="event not found")
    so_row = conn.execute(
        "SELECT * FROM sales_officers WHERE so_id = ?", (so_id,)
    ).fetchone()
    if so_row is None:
        raise HTTPException(status_code=404, detail="SO not found")

    cached = load_cached_report(conn, event_id) or {}
    created_at = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT OR REPLACE INTO assignments (assignment_id, event_id, decision, "
        "assigned_so_id, confidence, rationale, hold_reason, shortlist_json, "
        "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            f"ASG-{event_id}",
            event_id,
            "recommend",
            so_id,
            None,
            f"Manager override: {user.name} manually assigned {so_row['name']}.",
            None,
            json.dumps(cached.get("shortlist", [])),
            created_at,
        ),
    )
    conn.execute(
        "UPDATE absence_events SET status = 'resolved', end_date = ? WHERE event_id = ?",
        (datetime.now(timezone.utc).date().isoformat(), event_id),
    )
    conn.commit()
    return load_cached_report(conn, event_id)


@router.get("/manager/product-fit")
def product_fit(
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> list[dict]:
    """SO x product sell-through, trailing 90 days, banded good/watch/poor —
    the evidence the swap-vs-train recommendation acts on."""
    require_manager(user)
    rows = compute_product_fit(conn, REFERENCE_DATE)
    return [product_fit_to_dict(r) for r in rows]


@router.get("/manager/product-fit/{so_id}/{sku}/recommendation")
def development_recommendation(
    so_id: str,
    sku: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """Swap-vs-train recommendation for one weak SO x product pairing."""
    require_manager(user)
    return run_development_agent(conn, so_id, sku)


class CreateTrainingProgram(BaseModel):
    title: str
    target_sku: str | None = None
    target_skus: list[str] | None = None  # multi-product (#6)
    source_documents: list[str] = []
    delivery_mode: str = "reading"  # reading | quiz | interactive


@router.post("/manager/training-programs")
def create_training_program(
    body: CreateTrainingProgram,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_manager(user)
    return training_module.create_training_program(
        conn, body.title, body.target_sku, body.source_documents, body.delivery_mode,
        user.user_id, target_skus=body.target_skus,
    )


@router.get("/manager/training-programs")
def list_training_programs(
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> list[dict]:
    require_manager(user)
    return training_module.list_programs(conn)


@router.get("/manager/training-programs/{program_id}")
def get_training_program(
    program_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_manager(user)
    try:
        return training_module.get_program(conn, program_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/manager/training-programs/{program_id}/assign")
def assign_training_program(
    program_id: str,
    so_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_manager(user)
    try:
        return training_module.assign_course(conn, program_id, so_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/so/{so_id}/training-assignments")
def so_training_assignments(
    so_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> list[dict]:
    require_self_or_manager(user, so_id)
    return training_module.list_assignments_for_so(conn, so_id)


@router.post("/manager/training-assignments/{assignment_id}/complete")
def complete_training_assignment(
    assignment_id: str,
    score: float,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_manager(user)
    try:
        return training_module.complete_assignment(conn, assignment_id, score)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/manager/training-assignments/{assignment_id}/fit-recommendation")
def training_fit_recommendation(
    assignment_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """After a (completed) multi-product training, recommend which trained
    product best fits this SO to deploy on next (#6)."""
    require_manager(user)
    try:
        return training_module.recommend_fit_after_training(conn, assignment_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/so/{so_id}/territory")
def so_territory(
    so_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """An SO's own territory report (self or manager) — their territory, the
    other SOs in it, and the outlets (for the map)."""
    require_self_or_manager(user, so_id)
    row = conn.execute(
        "SELECT current_territory_id FROM sales_officers WHERE so_id = ?", (so_id,)
    ).fetchone()
    if row is None or row["current_territory_id"] is None:
        raise HTTPException(status_code=404, detail="SO has no assigned territory")
    try:
        return territory_report(conn, row["current_territory_id"])
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/manager/territories")
def list_territories(
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> list[dict]:
    """All territories with headline counts — backs the manager Territories
    index (the map-first list). Each row deep-links to its territory map."""
    require_manager(user)
    rows = conn.execute(
        """
        SELECT
            t.territory_id,
            t.name,
            t.region_code,
            t.demand_tier,
            (SELECT COUNT(*) FROM sales_officers s
                WHERE s.current_territory_id = t.territory_id) AS so_count,
            (SELECT COUNT(*) FROM outlets o
                WHERE o.territory_id = t.territory_id) AS outlet_count
        FROM territories t
        ORDER BY t.region_code, t.name
        """
    ).fetchall()
    return [dict(r) for r in rows]


@router.get("/manager/territory/{territory_id}/report")
def territory_report_endpoint(
    territory_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """Full territory report: every SO + every outlet (for the map)."""
    require_manager(user)
    try:
        return territory_report(conn, territory_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/manager/outlet/{outlet_id}")
def outlet_detail_endpoint(
    outlet_id: str,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    require_manager(user)
    try:
        return outlet_detail(conn, outlet_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class TurnMessage(BaseModel):
    role: str  # "user" (the rep) | "assistant" (the persona)
    content: str


class ScenarioIn(BaseModel):
    product: str | None = None
    persona_name: str | None = None
    persona_role: str | None = None
    competitor: str | None = None
    scheme: str | None = None
    language: str | None = None
    objective: str | None = None


def _scenario_from(sc: ScenarioIn | None) -> Scenario:
    s = Scenario()
    if sc:
        for f in ("product", "persona_name", "persona_role", "competitor", "scheme", "language", "objective"):
            v = getattr(sc, f)
            if v:
                setattr(s, f, v)
    return s


class RoleplayTurnIn(BaseModel):
    rep_message: str
    history: list[TurnMessage] = []
    scenario: ScenarioIn | None = None


class RoleplayScoreIn(BaseModel):
    history: list[TurnMessage] = []
    scenario: ScenarioIn | None = None


@router.post("/roleplay/turn")
def roleplay_turn_endpoint(
    body: RoleplayTurnIn,
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """One roleplay turn: the rep's line in, the persona's reply + the UI
    side-effects (mood, coach-canvas aid, objective beats, hint, done) out.
    Runs the Gemini-on-Vertex persona brain (coverage.roleplay)."""
    history = [{"role": m.role, "content": m.content} for m in body.history]
    return roleplay_turn(body.rep_message, history, _scenario_from(body.scenario))


@router.post("/roleplay/debrief")
def roleplay_debrief_endpoint(
    body: RoleplayScoreIn,
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """End-of-drill debrief: which beats landed, pass/fail, verdict, and the one
    thing to improve — the signal the loop-back writes into product-fit/roster."""
    history = [{"role": m.role, "content": m.content} for m in body.history]
    return score_drill(history, _scenario_from(body.scenario))


class CreateEvent(BaseModel):
    so_id: str
    reason: str = "unplanned_absence"


@router.post("/manager/events")
def create_event(
    body: CreateEvent,
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """TM raises a sudden coverage event for any SO (#9)."""
    require_manager(user)
    so = conn.execute(
        "SELECT so_id, current_territory_id FROM sales_officers WHERE so_id = ?",
        (body.so_id,),
    ).fetchone()
    if so is None:
        raise HTTPException(status_code=404, detail=f"no SO {body.so_id!r}")
    if so["current_territory_id"] is None:
        raise HTTPException(status_code=400, detail="SO has no assigned territory")

    existing = conn.execute(
        "SELECT event_id FROM absence_events WHERE so_id = ? AND status = 'open'",
        (body.so_id,),
    ).fetchone()
    if existing:
        raise HTTPException(status_code=409, detail=f"{body.so_id} already has an open event")

    count = conn.execute("SELECT COUNT(*) AS c FROM absence_events").fetchone()["c"]
    event_id = f"EVT-{count + 1:04d}"
    conn.execute(
        "INSERT INTO absence_events (event_id, so_id, territory_id, start_date, "
        "end_date, reason, status) VALUES (?, ?, ?, ?, ?, ?, 'open')",
        (
            event_id,
            body.so_id,
            so["current_territory_id"],
            datetime.now(timezone.utc).date().isoformat(),
            None,
            body.reason,
        ),
    )
    conn.commit()
    return {"event_id": event_id, "so_id": body.so_id, "status": "open"}


@router.post("/manager/roster/generate")
def generate_roster(
    conn: sqlite3.Connection = Depends(get_conn),
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """One-click roster of every active SO across products (#7)."""
    require_manager(user)
    return run_roster_agent(conn)
