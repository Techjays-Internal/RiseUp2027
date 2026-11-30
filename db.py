"""SQLite storage shared by every agent and page."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

DB_PATH = os.getenv("KITCHEN_DB", os.path.join(os.path.dirname(__file__), "data", "kitchen.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS menu (
    id INTEGER PRIMARY KEY, name TEXT UNIQUE, category TEXT, price REAL,
    prep_minutes INTEGER, veg INTEGER, allergens TEXT, available INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY, customer TEXT, phone TEXT, address TEXT, zone TEXT,
    items TEXT, total REAL, notes TEXT, channel TEXT,
    status TEXT,            -- placed | preparing | ready | out_for_delivery | delivered
    prep_ticket TEXT, created_at TEXT, ready_at TEXT
);
CREATE TABLE IF NOT EXISTS deliveries (
    order_id INTEGER PRIMARY KEY, rider TEXT, zone TEXT,
    promised_minutes INTEGER, actual_minutes INTEGER,
    status TEXT,            -- assigned | picked_up | delivered
    picked_up_at TEXT, delivered_at TEXT, delay_note TEXT
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY, order_id INTEGER, platform TEXT, rating INTEGER,
    text TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS action_items (
    id INTEGER PRIMARY KEY, title TEXT, detail TEXT, owner TEXT,
    status TEXT DEFAULT 'open', created_at TEXT
);
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with conn() as c:
        c.executescript(SCHEMA)


def now():
    return datetime.now().isoformat(timespec="seconds")


def rows(sql, params=()):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def execute(sql, params=()):
    with conn() as c:
        return c.execute(sql, params).lastrowid


# ---- menu ----
def get_menu():
    return rows("SELECT * FROM menu WHERE available = 1 ORDER BY category, name")


def find_menu_item(name):
    r = rows("SELECT * FROM menu WHERE lower(name) = lower(?) AND available = 1", (name.strip(),))
    return r[0] if r else None


# ---- orders ----
def create_order(customer, phone, address, zone, items, notes="", channel="chat"):
    total = round(sum(i["price"] * i["qty"] for i in items), 2)
    return execute(
        "INSERT INTO orders (customer, phone, address, zone, items, total, notes, channel, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?, 'placed', ?)",
        (customer, phone, address, zone, json.dumps(items), total, notes, channel, now()),
    )


def get_order(order_id):
    r = rows("SELECT * FROM orders WHERE id = ?", (order_id,))
    if not r:
        return None
    o = r[0]
    o["items"] = json.loads(o["items"])
    d = rows("SELECT * FROM deliveries WHERE order_id = ?", (order_id,))
    o["delivery"] = d[0] if d else None
    return o


def orders_by_status(*statuses):
    q = ",".join("?" * len(statuses))
    out = rows(f"SELECT * FROM orders WHERE status IN ({q}) ORDER BY created_at", statuses)
    for o in out:
        o["items"] = json.loads(o["items"])
    return out


def set_order_status(order_id, status, **fields):
    sets = ", ".join(["status = ?"] + [f"{k} = ?" for k in fields])
    execute(f"UPDATE orders SET {sets} WHERE id = ?", (status, *fields.values(), order_id))
