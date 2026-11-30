"""SQLite store: customers, products, orders, shipments, payments and the actions the agent takes."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 4  # bump when SCHEMA changes: ensure_db re-seeds an older store

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
    sku TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL CHECK (category IN ('electronics', 'clothing', 'home')),
    price INTEGER NOT NULL,
    in_stock INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id),
    sku TEXT NOT NULL REFERENCES products(sku),
    amount INTEGER NOT NULL,
    placed_on TEXT NOT NULL,
    delivered_on TEXT,                          -- NULL until delivered
    opened INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'delivered'
        CHECK (status IN ('placed', 'packed', 'shipped', 'delivered', 'cancelled')),
    payment_method TEXT NOT NULL DEFAULT 'prepaid' CHECK (payment_method IN ('prepaid', 'cod')),
    ship_address TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS shipments (
    order_id TEXT PRIMARY KEY REFERENCES orders(id),
    courier TEXT NOT NULL,
    tracking_no TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('in_transit', 'out_for_delivery', 'delivered')),
    shipped_on TEXT NOT NULL,
    eta TEXT NOT NULL,
    last_event TEXT NOT NULL,
    last_event_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL REFERENCES orders(id),
    amount INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('captured', 'failed')),
    method TEXT NOT NULL,
    reference TEXT NOT NULL,
    created_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,                       -- the conversation that took the action
    skill TEXT NOT NULL DEFAULT '',
    customer_id TEXT REFERENCES customers(id),  -- NULL: handoff before verification
    order_id TEXT REFERENCES orders(id),        -- NULL: request not about an order
    action TEXT NOT NULL,                       -- each skill's tool schema validates its actions
    status TEXT NOT NULL DEFAULT 'done'
        CHECK (status IN ('done', 'pending_approval', 'approved', 'rejected')),
    amount INTEGER NOT NULL DEFAULT 0,
    resolves INTEGER NOT NULL DEFAULT 1,        -- 1: closes the order (one per order); 0: e.g. address change
    reason TEXT NOT NULL,
    rule_ids TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    decided_at TEXT,                            -- human approval (P2): when, who, why
    decided_by TEXT,
    decision_note TEXT
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


def schema_version(db_path: Path) -> int:
    conn = sqlite3.connect(db_path)  # closed explicitly: `with` only commits, and Windows locks open files
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
