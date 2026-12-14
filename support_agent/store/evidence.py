"""Evidence on file for disputed deliveries, and the log of what each conversation has read.

Kept in the store package because two skills read it: claims (the investigation) and delivery (which
steps aside for an order that has evidence). `evidence_views` is an audit log, not an action, so it is
written here and not through guards.record_action.
"""

from __future__ import annotations

import json
from pathlib import Path

from .database import connect


def rows(db_path: Path, order_id: str) -> list[dict]:
    """Every evidence row for an order, roots first, with `detail` and `leads` parsed. Empty: not a claim order."""
    with connect(db_path) as conn:
        found = conn.execute("SELECT * FROM evidence WHERE order_id = ? ORDER BY root DESC, rowid", (order_id,)).fetchall()
    return [{**dict(r), "detail": json.loads(r["detail"]), "leads": json.loads(r["leads"]),
             "hard": bool(r["hard"]), "root": bool(r["root"]), "fails_first": bool(r["fails_first"])}
            for r in found]


def has_evidence(db_path: Path, order_id: str) -> bool:
    with connect(db_path) as conn:
        return conn.execute("SELECT 1 FROM evidence WHERE order_id = ? LIMIT 1", (order_id,)).fetchone() is not None


def viewed(db_path: Path, run_id: str, order_id: str) -> set[str]:
    """Sources this conversation has read successfully for the order."""
    with connect(db_path) as conn:
        return {r["source"] for r in conn.execute(
            "SELECT DISTINCT source FROM evidence_views WHERE run_id = ? AND order_id = ? AND ok = 1",
            (run_id, order_id))}


def attempts(db_path: Path, run_id: str, order_id: str, source: str) -> int:
    """How many times this conversation has tried to read a source, failed attempts included."""
    with connect(db_path) as conn:
        return conn.execute("SELECT COUNT(*) FROM evidence_views WHERE run_id = ? AND order_id = ? AND source = ?",
                            (run_id, order_id, source)).fetchone()[0]


def log_view(db_path: Path, run_id: str, order_id: str, source: str, ok: bool) -> None:
    with connect(db_path) as conn:
        conn.execute("INSERT INTO evidence_views (run_id, order_id, source, ok) VALUES (?, ?, ?, ?)",
                     (run_id, order_id, source, int(ok)))
