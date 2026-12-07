"""State that outlives a run: every run, every drafted recovery claim and every human decision.

SQLite in state/warrantylens.db (not committed). A draft is only ever changed by a person, and
approving one needs the claim ID typed back as confirmation.
"""
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.environ.get("WL_DB_PATH") or Path(__file__).resolve().parent.parent / "state" / "warrantylens.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, claim_id TEXT, finished_at TEXT, status TEXT, decision TEXT,
    reason_code TEXT, amount INTEGER, supplier TEXT, model_calls INTEGER, tokens INTEGER,
    cost_usd REAL, latency_ms INTEGER, trace_file TEXT, faults TEXT
);
CREATE TABLE IF NOT EXISTS drafts (
    draft_id TEXT PRIMARY KEY, run_id TEXT, claim_id TEXT, part_number TEXT, supplier TEXT,
    amount INTEGER, basis TEXT, status TEXT, created_at TEXT, decided_at TEXT, decided_by TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS audit (
    at TEXT, draft_id TEXT, action TEXT, actor TEXT, detail TEXT
);
"""

OPEN = ("PENDING_HUMAN_APPROVAL", "APPROVED")


class ConfirmationError(ValueError):
    """The person did not confirm the action correctly."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = Path(path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def save_run(trace: dict, path=None) -> None:
    d, t = trace.get("decision") or {}, trace["totals"]
    with closing(connect(path)) as db, db:
        db.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            trace["run_id"], trace["claim_id"], trace["finished_at"], trace["status"], d.get("decision"),
            d.get("reason_code"), d.get("amount"), d.get("supplier"), t["model_calls"],
            t["input_tokens"] + t["output_tokens"], t["cost_usd"], t["latency_ms"], trace.get("trace_file"),
            json.dumps(trace.get("faults") or {}),
        ))


def create_draft(trace: dict, path=None) -> dict:
    """Create a draft for a RECOVER decision. A claim never gets a second open draft (no double charging)."""
    d = trace["decision"]
    with closing(connect(path)) as db, db:
        existing = db.execute(f"SELECT * FROM drafts WHERE claim_id=? AND status IN {OPEN}", (d["claim_id"],)).fetchone()
        if existing:
            return {**dict(existing), "already_exists": True}
        n = db.execute("SELECT COUNT(*) FROM drafts").fetchone()[0] + 1
        draft = {"draft_id": f"D-{n:04d}", "run_id": trace["run_id"], "claim_id": d["claim_id"],
                 "part_number": d["part_number"], "supplier": d["supplier"], "amount": d["amount"],
                 "basis": d["explanation"], "status": "PENDING_HUMAN_APPROVAL", "created_at": _now(),
                 "decided_at": None, "decided_by": None, "note": None}
        db.execute("INSERT INTO drafts VALUES (:draft_id,:run_id,:claim_id,:part_number,:supplier,:amount,:basis,"
                   ":status,:created_at,:decided_at,:decided_by,:note)", draft)
        db.execute("INSERT INTO audit VALUES (?,?,?,?,?)", (_now(), draft["draft_id"], "CREATED", "agent",
                                                            f"{d['supplier']} Rs {d['amount']}"))
        return draft


def decide(draft_id: str, approve: bool, confirm_claim_id: str, actor: str, note: str = "", path=None) -> dict:
    """The only write action in the product. It needs the claim ID typed back, and only a pending draft can change."""
    with closing(connect(path)) as db, db:
        row = db.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone()
        if row is None:
            raise ConfirmationError(f"No draft {draft_id}")
        if row["status"] != "PENDING_HUMAN_APPROVAL":
            raise ConfirmationError(f"{draft_id} is already {row['status']}")
        if (confirm_claim_id or "").strip().upper() != row["claim_id"]:
            raise ConfirmationError(f"Confirmation failed: type the claim ID {row['claim_id']} to confirm")
        if not (actor or "").strip():
            raise ConfirmationError("Say who is approving")
        status = "APPROVED" if approve else "REJECTED"
        db.execute("UPDATE drafts SET status=?, decided_at=?, decided_by=?, note=? WHERE draft_id=?",
                   (status, _now(), actor.strip(), note, draft_id))
        db.execute("INSERT INTO audit VALUES (?,?,?,?,?)", (_now(), draft_id, status, actor.strip(), note))
        return dict(db.execute("SELECT * FROM drafts WHERE draft_id=?", (draft_id,)).fetchone())


def list_drafts(path=None) -> list[dict]:
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute("SELECT * FROM drafts ORDER BY created_at DESC")]


def list_runs(limit: int = 50, path=None) -> list[dict]:
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute("SELECT * FROM runs ORDER BY finished_at DESC LIMIT ?", (limit,))]


def get_run(run_id: str, path=None) -> dict | None:
    with closing(connect(path)) as db:
        row = db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
        return dict(row) if row else None


def audit_log(path=None) -> list[dict]:
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute("SELECT * FROM audit ORDER BY at DESC LIMIT 100")]
