"""Training program designer + course assignment.

Manager picks a target product, a delivery mode, and source documents (text
titles/snippets for now — real document upload/embedding is a larger RAG
pipeline noted as a follow-up, not built here, per tooling-strategy.md's
"what a formal eval framework would add" style honesty about scope cuts).
One bounded LLM call drafts a curriculum outline from those documents; same
resilience pattern as every other agent in this project — a deterministic
templated outline if the call fails, never a hard failure.
"""

import json
import sqlite3
from datetime import datetime, timezone

from .llm import get_client

MAX_RETRIES = 2

CURRICULUM_SYSTEM_PROMPT = """You design a short training curriculum for an \
FMCG/pharma field-force Sales Officer, from the manager's source documents. \
Produce 3-5 modules, each with a one-line description grounded in the \
documents given — don't invent product facts not present in them. Respond \
with ONLY a JSON object:
{"modules": [{"title": "...", "description": "..."}]}
"""


def _draft_curriculum(target_sku: str, source_documents: list[str], delivery_mode: str) -> tuple[list[dict], bool]:
    """Returns (modules, used_fallback)."""
    user_prompt = json.dumps(
        {"target_sku": target_sku, "delivery_mode": delivery_mode, "source_documents": source_documents}
    )
    messages = [
        {"role": "system", "content": CURRICULUM_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    for attempt in range(MAX_RETRIES + 1):
        try:
            completion = get_client().chat.completions.create(
                model=settings.gemini_model,
                response_format={"type": "json_object"},
                messages=messages,
            )
            raw = completion.choices[0].message.content or "{}"
            parsed = json.loads(raw)
            modules = parsed["modules"]
            if not isinstance(modules, list) or not modules:
                raise ValueError("modules must be a non-empty list")
            for m in modules:
                if "title" not in m or "description" not in m:
                    raise ValueError("each module needs title and description")
            return modules, False
        except Exception as exc:
            messages.append(
                {"role": "user", "content": f"Your previous response was invalid: {exc}. Reply again with ONLY the corrected JSON."}
            )

    # Deterministic fallback — generic but usable, never a hard failure.
    doc_note = f"covering: {', '.join(source_documents)}" if source_documents else "general product knowledge"
    return (
        [
            {"title": "Product overview", "description": f"Core facts for {target_sku}, {doc_note}."},
            {"title": "Key selling points", "description": "What makes this product a strong pitch to outlets."},
            {"title": "Objection handling", "description": "Common pushback and how to respond."},
            {"title": "Assessment", "description": "Quiz or field interview to confirm readiness."},
        ],
        True,
    )


def create_training_program(
    conn: sqlite3.Connection,
    title: str,
    target_sku: str | None,
    source_documents: list[str],
    delivery_mode: str,
    created_by: str,
    target_skus: list[str] | None = None,
) -> dict:
    # Multi-product (#6): target_skus is the full list; target_sku stays as the
    # first one for back-compat with the single-product callers/UI.
    skus = target_skus if target_skus else ([target_sku] if target_sku else [])
    primary = skus[0] if skus else None
    modules, used_fallback = _draft_curriculum(
        ", ".join(skus) if skus else "general", source_documents, delivery_mode
    )
    program_id = f"PROG-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
    created_at = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO training_programs (program_id, title, target_sku, target_skus, "
        "source_documents, delivery_mode, curriculum, created_by, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            program_id,
            title,
            primary,
            json.dumps(skus),
            json.dumps(source_documents),
            delivery_mode,
            json.dumps({"modules": modules, "used_fallback": used_fallback}),
            created_by,
            created_at,
        ),
    )
    conn.commit()
    return get_program(conn, program_id)


def get_program(conn: sqlite3.Connection, program_id: str) -> dict:
    row = conn.execute("SELECT * FROM training_programs WHERE program_id = ?", (program_id,)).fetchone()
    if row is None:
        raise ValueError(f"no training program {program_id!r}")
    curriculum = json.loads(row["curriculum"]) if row["curriculum"] else {"modules": [], "used_fallback": False}
    assignments = conn.execute(
        "SELECT a.*, s.name AS so_name FROM course_assignments a "
        "JOIN sales_officers s ON s.so_id = a.so_id WHERE a.program_id = ?",
        (program_id,),
    ).fetchall()
    try:
        target_skus = json.loads(row["target_skus"]) if row["target_skus"] else []
    except (KeyError, IndexError):
        target_skus = [row["target_sku"]] if row["target_sku"] else []
    return {
        "program_id": row["program_id"],
        "title": row["title"],
        "target_sku": row["target_sku"],
        "target_skus": target_skus,
        "source_documents": json.loads(row["source_documents"]),
        "delivery_mode": row["delivery_mode"],
        "modules": curriculum["modules"],
        "used_fallback_curriculum": curriculum.get("used_fallback", False),
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "assignments": [
            {
                "assignment_id": a["assignment_id"],
                "so_id": a["so_id"],
                "so_name": a["so_name"],
                "status": a["status"],
                "assigned_at": a["assigned_at"],
                "completed_at": a["completed_at"],
                "score": a["score"],
            }
            for a in assignments
        ],
    }


def list_programs(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT program_id FROM training_programs ORDER BY created_at DESC").fetchall()
    return [get_program(conn, r["program_id"]) for r in rows]


def assign_course(conn: sqlite3.Connection, program_id: str, so_id: str) -> dict:
    get_program(conn, program_id)  # raises if missing
    so = conn.execute("SELECT so_id FROM sales_officers WHERE so_id = ?", (so_id,)).fetchone()
    if so is None:
        raise ValueError(f"no SO {so_id!r}")
    assignment_id = f"CA-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
    assigned_at = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "INSERT INTO course_assignments (assignment_id, program_id, so_id, status, assigned_at) "
        "VALUES (?, ?, ?, 'assigned', ?)",
        (assignment_id, program_id, so_id, assigned_at),
    )
    conn.commit()
    return get_program(conn, program_id)


def list_assignments_for_so(conn: sqlite3.Connection, so_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT a.*, p.title, p.target_sku, p.delivery_mode FROM course_assignments a "
        "JOIN training_programs p ON p.program_id = a.program_id WHERE a.so_id = ? "
        "ORDER BY a.assigned_at DESC",
        (so_id,),
    ).fetchall()
    return [
        {
            "assignment_id": r["assignment_id"],
            "program_id": r["program_id"],
            "title": r["title"],
            "target_sku": r["target_sku"],
            "delivery_mode": r["delivery_mode"],
            "status": r["status"],
            "assigned_at": r["assigned_at"],
            "completed_at": r["completed_at"],
            "score": r["score"],
        }
        for r in rows
    ]


def complete_assignment(conn: sqlite3.Connection, assignment_id: str, score: float) -> dict:
    row = conn.execute("SELECT * FROM course_assignments WHERE assignment_id = ?", (assignment_id,)).fetchone()
    if row is None:
        raise ValueError(f"no assignment {assignment_id!r}")
    conn.execute(
        "UPDATE course_assignments SET status = 'completed', completed_at = ?, score = ? WHERE assignment_id = ?",
        (datetime.now(timezone.utc).isoformat(), score, assignment_id),
    )
    conn.commit()
    return get_program(conn, row["program_id"])


FIT_SYSTEM_PROMPT = """An SO just completed training on several products and \
took an assessment. Given the products trained, the assessment score, and the \
SO's recent sell-through on each of those products, recommend which SINGLE \
product is the best fit to deploy them on next. Ground it in the evidence. \
Respond with ONLY: {"best_sku": "SKU003", "confidence": 0.8, "rationale": "..."}
"""


def recommend_fit_after_training(conn: sqlite3.Connection, assignment_id: str) -> dict:
    """After a multi-product training's assessment, rank which trained product
    best fits this SO (#6). Bounded LLM call + deterministic fallback — same
    pattern as every other agent here."""
    import json as _json
    from datetime import date as _date

    from .product_fit import compute_product_fit

    row = conn.execute(
        "SELECT a.*, p.target_skus, p.title FROM course_assignments a "
        "JOIN training_programs p ON p.program_id = a.program_id WHERE a.assignment_id = ?",
        (assignment_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"no assignment {assignment_id!r}")
    skus = _json.loads(row["target_skus"]) if row["target_skus"] else []
    if not skus:
        raise ValueError("this training program has no target products to rank")

    from .seed import REFERENCE_DATE

    fit_rows = {
        r.sku: r.sell_through_rate
        for r in compute_product_fit(conn, REFERENCE_DATE)
        if r.so_id == row["so_id"] and r.sku in skus
    }
    evidence = {
        "so_id": row["so_id"],
        "assessment_score": row["score"],
        "trained_products": [
            {"sku": s, "recent_sell_through": fit_rows.get(s)} for s in skus
        ],
    }

    messages = [
        {"role": "system", "content": FIT_SYSTEM_PROMPT},
        {"role": "user", "content": _json.dumps(evidence)},
    ]
    for _ in range(MAX_RETRIES + 1):
        try:
            completion = get_client().chat.completions.create(
                model=settings.gemini_model,
                response_format={"type": "json_object"},
                messages=messages,
            )
            parsed = _json.loads(completion.choices[0].message.content or "{}")
            if parsed.get("best_sku") not in skus:
                raise ValueError("best_sku must be one of the trained products")
            if not (0 <= float(parsed["confidence"]) <= 1):
                raise ValueError("confidence must be in [0,1]")
            return {**parsed, "used_fallback": False, "trained_products": skus}
        except Exception as exc:
            messages.append(
                {"role": "user", "content": f"Invalid: {exc}. Reply again with ONLY the corrected JSON."}
            )

    # Fallback: highest recent sell-through among trained products.
    ranked = sorted(skus, key=lambda s: fit_rows.get(s) or 0.0, reverse=True)
    best = ranked[0]
    return {
        "best_sku": best,
        "confidence": 0.6,
        "rationale": (
            f"Deterministic fallback: of the trained products, {best} has the strongest recent "
            f"sell-through ({(fit_rows.get(best) or 0) * 100:.0f}%) — best fit to deploy on next."
        ),
        "used_fallback": True,
        "trained_products": skus,
    }
