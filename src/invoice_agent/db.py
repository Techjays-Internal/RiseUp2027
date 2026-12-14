"""SQLite schema for the synthetic AP system and a read-only connection helper."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE vendors (
    vendor_id TEXT PRIMARY KEY,
    name      TEXT NOT NULL,
    tax_id    TEXT NOT NULL UNIQUE,
    status    TEXT NOT NULL CHECK (status IN ('active', 'blocked')),
    address   TEXT NOT NULL
);
CREATE TABLE purchase_orders (
    po_number  TEXT PRIMARY KEY,
    vendor_id  TEXT NOT NULL REFERENCES vendors (vendor_id),
    status     TEXT NOT NULL CHECK (status IN ('open', 'closed')),
    order_date TEXT NOT NULL
);
CREATE TABLE po_lines (
    po_number   TEXT NOT NULL REFERENCES purchase_orders (po_number),
    line_no     INTEGER NOT NULL,
    sku         TEXT NOT NULL,
    description TEXT NOT NULL,
    qty_ordered INTEGER NOT NULL,
    unit_price  REAL NOT NULL,
    PRIMARY KEY (po_number, line_no)
);
CREATE TABLE goods_receipts (
    receipt_id    TEXT PRIMARY KEY,
    po_number     TEXT NOT NULL REFERENCES purchase_orders (po_number),
    sku           TEXT NOT NULL,
    qty_received  INTEGER NOT NULL,
    received_date TEXT NOT NULL
);
CREATE TABLE invoice_history (
    vendor_id      TEXT NOT NULL REFERENCES vendors (vendor_id),
    invoice_number TEXT NOT NULL,
    invoice_date   TEXT NOT NULL,
    total          REAL NOT NULL,
    po_number      TEXT,
    status         TEXT NOT NULL,
    PRIMARY KEY (vendor_id, invoice_number)
);
"""


def connect_ro(path: Path | None = None) -> closing[sqlite3.Connection]:
    db_path = path or config.DB_PATH
    if not db_path.exists():
        raise FileNotFoundError(f"{db_path} not found; run `invoice-agent generate` first")
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return closing(conn)
