"""The web app's own SQLite store: sessions, messages, approvals and escalations."""

import json
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA = Path(__file__).with_name("app_schema.sql")
REMEDY_DONE = {"refunded", "replaced", "cancelled", "escalated", "refused"}


def _connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def _all(path, sql, args=()) -> list[dict]:
    with closing(_connect(path)) as conn:
        return [dict(r) for r in conn.execute(sql, args)]


def _one(path, sql, args=()) -> dict | None:
    rows = _all(path, sql, args)
    return rows[0] if rows else None


def _write(path, sql, args=()) -> sqlite3.Cursor:
    with closing(_connect(path)) as conn, conn:
        return conn.execute(sql, args)


def init(path: Path) -> None:
    with closing(_connect(path)) as conn, conn:
        conn.executescript(SCHEMA.read_text())
        # An app.db made before resolved_at existed: CREATE TABLE IF NOT EXISTS keeps the old table.
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)")}
        if "resolved_at" not in columns:
            conn.execute("ALTER TABLE sessions ADD COLUMN resolved_at TEXT")


def open_session_for(path, customer_id: str, customer_email: str, now: str) -> dict:
    with closing(_connect(path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM sessions WHERE customer_id=? AND state!='closed' "
            "ORDER BY created_at DESC LIMIT 1",
            (customer_id,),
        ).fetchone()
        if row:
            return dict(row)
        sid = secrets.token_urlsafe(9)
        conn.execute(
            "INSERT INTO sessions (id, customer_id, customer_email, state, busy, turns, "
            "thread_id, created_at) VALUES (?,?,?,?,0,0,?,?)",
            (sid, customer_id, customer_email, "active", f"web-{sid}", now),
        )
        return dict(conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone())


def get_session(path, session_id: str) -> dict | None:
    return _one(path, "SELECT * FROM sessions WHERE id=?", (session_id,))


def add_message(path, session_id, role, text, now, run_id=None, paused_run_id=None) -> int:
    with closing(_connect(path)) as conn, conn:
        cur = conn.execute(
            "INSERT INTO messages (session_id, role, text, run_id, paused_run_id, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (session_id, role, text, run_id, paused_run_id, now),
        )
        if role == "customer":
            conn.execute(
                "UPDATE sessions SET last_customer_at=? WHERE id=?", (now, session_id)
            )
        return cur.lastrowid


def messages_after(path, session_id, after_id: int) -> list[dict]:
    return _all(
        path,
        "SELECT * FROM messages WHERE session_id=? AND id>? ORDER BY id",
        (session_id, after_id),
    )


def claim_turn(path, session_id) -> bool:
    cur = _write(
        path,
        "UPDATE sessions SET busy=1, turns=turns+1 "
        "WHERE id=? AND busy=0 AND state IN ('active','resolved')",
        (session_id,),
    )
    return cur.rowcount == 1


def finish_turn(path, session_id, state: str, now: str) -> None:
    """Unlock the session in its new state; entering (or staying) resolved stamps resolved_at."""
    _write(
        path,
        "UPDATE sessions SET state=?, busy=0, "
        "resolved_at=CASE WHEN ?='resolved' THEN ? ELSE resolved_at END WHERE id=?",
        (state, state, now, session_id),
    )


def close_if_idle_resolved(path, session_id) -> bool:
    cur = _write(
        path,
        "UPDATE sessions SET state='closed' WHERE id=? AND state='resolved' AND busy=0",
        (session_id,),
    )
    return cur.rowcount == 1


def add_approval(
    path, session_id, run_id, thread_id, approval_id, interrupt_id, payload: dict, now
) -> int:
    cur = _write(
        path,
        "INSERT INTO approvals (session_id, run_id, thread_id, approval_id, interrupt_id, "
        "payload, status, created_at) VALUES (?,?,?,?,?,?,'pending',?)",
        (session_id, run_id, thread_id, approval_id, interrupt_id, json.dumps(payload), now),
    )
    return cur.lastrowid


def decide_approval(path, approval_row_id, decision: str, note, now) -> dict | None:
    """Decide a pending approval; None if it is missing or already decided. The returned row carries
    `remaining`: how many approvals of the same run are still pending, counted in the same
    transaction, so exactly one decider of a run sees 0."""
    status = "approved" if decision == "approve" else "denied"
    with closing(_connect(path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE approvals SET status=?, note=?, decided_at=? WHERE id=? AND status='pending'",
            (status, note, now, approval_row_id),
        )
        if cur.rowcount != 1:
            return None
        row = dict(conn.execute("SELECT * FROM approvals WHERE id=?", (approval_row_id,)).fetchone())
        row["remaining"] = conn.execute(
            "SELECT COUNT(*) FROM approvals WHERE run_id=? AND status='pending'", (row["run_id"],)
        ).fetchone()[0]
    return _parse(row)


def _parse(row: dict | None) -> dict | None:
    if row is not None:
        row["payload"] = json.loads(row["payload"])
    return row


def _approvals(path, sql, args=()) -> list[dict]:
    return [_parse(r) for r in _all(path, sql, args)]


def pending_for_run(path, run_id) -> list[dict]:
    return _approvals(
        path,
        "SELECT * FROM approvals WHERE run_id=? AND status='pending' ORDER BY id",
        (run_id,),
    )


def approvals_for_run(path, run_id) -> list[dict]:
    return _approvals(path, "SELECT * FROM approvals WHERE run_id=? ORDER BY id", (run_id,))


def queue(path) -> dict:
    pending = _approvals(
        path, "SELECT * FROM approvals WHERE status='pending' ORDER BY created_at, id"
    )
    recent = _approvals(
        path,
        "SELECT * FROM approvals WHERE status!='pending' "
        "ORDER BY decided_at DESC, id DESC LIMIT 20",
    )
    return {"pending": pending, "recent": recent}


def add_escalation(path, store_escalation_id, session_id, run_id, order_id, reason, created_at) -> bool:
    """Link a store escalation to its chat; False if it is already linked (recording twice is harmless)."""
    cur = _write(
        path,
        "INSERT OR IGNORE INTO escalations (store_escalation_id, session_id, run_id, order_id, reason, "
        "status, created_at) VALUES (?,?,?,?,?,'open',?)",
        (store_escalation_id, session_id, run_id, order_id, reason, created_at),
    )
    return cur.rowcount == 1


def linked_store_escalation_ids(path) -> set[int]:
    return {r["store_escalation_id"] for r in _all(path, "SELECT store_escalation_id FROM escalations")}


def handle_escalation(path, row_id, note, now) -> dict | None:
    """Mark an open escalation handled; None if it is missing or already handled."""
    with closing(_connect(path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            "UPDATE escalations SET status='handled', note=?, handled_at=? WHERE id=? AND status='open'",
            (note, now, row_id),
        )
        if cur.rowcount != 1:
            return None
        return dict(conn.execute("SELECT * FROM escalations WHERE id=?", (row_id,)).fetchone())


def escalation_queue(path) -> dict:
    """Open escalations, oldest first, and the 20 most recently handled."""
    return {
        "open": _all(path, "SELECT * FROM escalations WHERE status='open' ORDER BY created_at, id"),
        "handled": _all(path, "SELECT * FROM escalations WHERE status='handled' "
                              "ORDER BY handled_at DESC, id DESC LIMIT 20"),
    }


def escalation_status(path, store_escalation_ids: list[int]) -> str:
    """'open' if any of these store escalations is open or not yet linked, else 'handled'."""
    marks = ",".join("?" * len(store_escalation_ids))
    rows = _all(path, f"SELECT status FROM escalations WHERE store_escalation_id IN ({marks})", store_escalation_ids)
    if len(rows) < len(store_escalation_ids) or any(r["status"] == "open" for r in rows):
        return "open"
    return "handled"


def closed_sessions(path, customer_id: str, limit: int = 20, exclude: str | None = None) -> list[dict]:
    """The customer's closed chats, newest first, each with its message count, first customer message,
    and when it was closed (the time of its last message)."""
    return _all(
        path,
        "SELECT s.id, s.created_at, "
        "(SELECT COUNT(*) FROM messages m WHERE m.session_id=s.id AND m.role!='system') AS message_count, "
        "(SELECT text FROM messages m WHERE m.session_id=s.id AND m.role='customer' ORDER BY m.id LIMIT 1) AS preview, "
        "(SELECT created_at FROM messages m WHERE m.session_id=s.id ORDER BY m.id DESC LIMIT 1) AS closed_at "
        "FROM sessions s WHERE s.customer_id=? AND s.state='closed' AND s.id IS NOT ? "
        "ORDER BY s.created_at DESC, s.id DESC LIMIT ?",
        (customer_id, exclude, limit),
    )


def session_approvals(path, session_id: str) -> list[dict]:
    return _approvals(path, "SELECT * FROM approvals WHERE session_id=? ORDER BY id", (session_id,))


def session_escalations(path, session_id: str) -> list[dict]:
    return _all(path, "SELECT * FROM escalations WHERE session_id=? ORDER BY id", (session_id,))


def latest_session_for(path, customer_id: str) -> dict | None:
    return _one(path, "SELECT * FROM sessions WHERE customer_id=? ORDER BY created_at DESC, id DESC LIMIT 1",
                (customer_id,))


def resolved_idle(path, cutoff: str) -> list[dict]:
    """Resolved, idle sessions whose last customer message and resolution are both before cutoff."""
    return _all(
        path,
        "SELECT * FROM sessions WHERE state='resolved' AND busy=0 "
        "AND MAX(COALESCE(last_customer_at, ''), COALESCE(resolved_at, '')) < ?",
        (cutoff,),
    )


def busy_session_ids(path) -> list[str]:
    return [r["id"] for r in _all(path, "SELECT id FROM sessions WHERE busy=1 ORDER BY id")]


def unresumed_runs(path) -> list[str]:
    """Run ids whose approvals are all decided but whose resumed reply never arrived: for each session
    awaiting approval, its latest paused run, if nothing is pending, something is decided and no
    message carries that run as paused_run_id."""
    found = []
    for s in _all(path, "SELECT id FROM sessions WHERE state='awaiting_approval' ORDER BY id"):
        latest = _one(path, "SELECT run_id FROM approvals WHERE session_id=? ORDER BY id DESC LIMIT 1", (s["id"],))
        if latest is None:
            continue
        run_id = latest["run_id"]
        statuses = {r["status"] for r in _all(path, "SELECT status FROM approvals WHERE run_id=?", (run_id,))}
        replied = _one(path, "SELECT 1 FROM messages WHERE paused_run_id=? LIMIT 1", (run_id,))
        if "pending" not in statuses and statuses and replied is None:
            found.append(run_id)
    return found


def state_after(outcome: str, stop_reason: str) -> str:
    if stop_reason == "paused":
        return "awaiting_approval"
    return "resolved" if outcome in REMEDY_DONE else "active"
