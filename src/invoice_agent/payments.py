"""The agent's one write: put an approved invoice in the payment queue (schedule_payment).

The model has no tool for this. After the harness accepts an APPROVE, the run pauses and a
person confirms (`invoice-agent confirm <run-id> --yes`); only then is a row written. The
queue is idempotent: one row per vendor + invoice number (case and spaces ignored), so a
repeated confirm, a resumed run or a second run on the same invoice cannot pay it twice.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from . import db

SCHEMA = """
CREATE TABLE IF NOT EXISTS payment_queue (
    id             INTEGER PRIMARY KEY,
    vendor_id      TEXT NOT NULL,
    invoice_number TEXT NOT NULL,
    invoice_key    TEXT NOT NULL,          -- invoice number, upper case, no spaces
    po_number      TEXT,
    amount         REAL NOT NULL,
    run_id         TEXT NOT NULL,
    approved_by    TEXT NOT NULL,
    queued_at      TEXT NOT NULL,
    UNIQUE (vendor_id, invoice_key)
);
"""


def proposal(decision: dict) -> dict:
    """What the person is asked to confirm, taken from the accepted decision."""
    return {"action": "schedule_payment", "vendor_id": decision["vendor_id"],
            "invoice_number": decision["invoice_number"], "po_number": decision.get("po_number"),
            "amount": decision["invoice_total"]}


def vendor_payable(vendor_id: str) -> str | None:
    """Re-check in the vendor master just before writing; the model's word is not enough."""
    with db.connect_ro() as conn:
        row = conn.execute("SELECT status FROM vendors WHERE vendor_id = ?", (vendor_id,)).fetchone()
    if row is None:
        return f"vendor {vendor_id} is not in the vendor master"
    return None if row["status"] == "active" else f"vendor {vendor_id} is {row['status']}"


def schedule_payment(db_path: str, prop: dict, run_id: str, approved_by: str) -> dict:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    key = "".join(prop["invoice_number"].split()).upper()
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.executescript(SCHEMA)
        cur = conn.execute(
            "INSERT OR IGNORE INTO payment_queue (vendor_id, invoice_number, invoice_key, po_number, amount,"
            " run_id, approved_by, queued_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (prop["vendor_id"], prop["invoice_number"], key, prop.get("po_number"), prop["amount"], run_id,
             approved_by, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        row = conn.execute("SELECT id, run_id, queued_at FROM payment_queue WHERE vendor_id = ? AND invoice_key = ?",
                           (prop["vendor_id"], key)).fetchone()
    status = "queued" if cur.rowcount == 1 else "already_queued"
    return {"status": status, "queue_id": row[0], "queued_by_run": row[1], "queued_at": row[2],
            "approved_by": approved_by, **{k: prop[k] for k in ("vendor_id", "invoice_number", "amount")}}
