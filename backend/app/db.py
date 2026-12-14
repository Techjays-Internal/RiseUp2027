"""SQLite persistence: settings, agent state, detections, orders and activity logs."""

import json
import sqlite3
import threading
from datetime import datetime, timezone

from . import watchlist
from .config import DATA_DIR, DEFAULT_SETTINGS, SETTING_CHOICES

_conn = sqlite3.connect(DATA_DIR / "fridge.db", check_same_thread=False, isolation_level=None)
_conn.row_factory = sqlite3.Row
_lock = threading.RLock()

# Orders in these states block a new replenishment (duplicate-order prevention).
ACTIVE_STATUSES = (
    "preparing",
    "prepare_failed",
    "awaiting_confirmation",
    "blocked_max_value",
    "placing",
    "unknown",
    "duplicate_suspected",
    "placed",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    source TEXT NOT NULL,
    image_count INTEGER NOT NULL,
    image_visibility TEXT,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    data TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    level TEXT NOT NULL,
    source TEXT NOT NULL,
    message TEXT NOT NULL
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init() -> None:
    with _lock:
        _conn.executescript(SCHEMA)


def _exec(sql: str, params: tuple = ()) -> sqlite3.Cursor:
    with _lock:
        return _conn.execute(sql, params)


def _rows(sql: str, params: tuple = ()) -> list[dict]:
    with _lock:
        return [dict(r) for r in _conn.execute(sql, params).fetchall()]


# ---------- settings ----------

def get_settings() -> dict:
    stored = {r["key"]: json.loads(r["value"]) for r in _rows("SELECT key, value FROM settings")}
    return {**DEFAULT_SETTINGS, **{k: v for k, v in stored.items() if k in DEFAULT_SETTINGS}}


def update_settings(patch: dict) -> dict:
    current = get_settings()
    for key, value in patch.items():
        if key not in DEFAULT_SETTINGS:
            raise ValueError(f"Unknown setting: {key}")
        default = DEFAULT_SETTINGS[key]
        if key == "watchlist":
            current[key] = watchlist.normalize(value)
            continue
        try:
            if isinstance(default, bool):
                value = value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
            elif isinstance(default, int):
                value = int(value)
            elif isinstance(default, float):
                value = float(value)
            else:
                value = str(value).strip()
        except (TypeError, ValueError):
            raise ValueError(f"Invalid value for {key}: {value!r}")
        if key in SETTING_CHOICES and value not in SETTING_CHOICES[key]:
            raise ValueError(f"{key} must be one of {sorted(SETTING_CHOICES[key])}")
        current[key] = value
    if current["consecutive_required"] < 1:
        raise ValueError("Consecutive detections must be at least 1")
    if not 0 <= current["min_confidence"] <= 1:
        raise ValueError("Minimum confidence must be between 0 and 1")
    if not 0 <= current["auto_checkout_delay_seconds"] <= 600:
        raise ValueError("Auto-order delay must be between 0 and 600 seconds")
    if current["max_order_value"] <= 0:
        raise ValueError("Maximum order value must be positive")
    with _lock:
        for key in patch:
            _conn.execute(
                "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(current[key])),
            )
    return current


# ---------- key/value agent state ----------

def get_state(key: str, default=None):
    rows = _rows("SELECT value FROM state WHERE key=?", (key,))
    return json.loads(rows[0]["value"]) if rows else default


def set_state(key: str, value) -> None:
    _exec(
        "INSERT INTO state(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )


# ---------- logs ----------

def add_log(level: str, source: str, message: str) -> None:
    _exec("INSERT INTO logs(ts, level, source, message) VALUES(?,?,?,?)", (now(), level, source, message))
    print(f"[{level.upper():5}] {source}: {message}", flush=True)


def recent_logs(limit: int = 60) -> list[dict]:
    return _rows("SELECT * FROM logs ORDER BY id DESC LIMIT ?", (limit,))


# ---------- detections ----------

def add_scan(source: str, image_count: int, payload: dict) -> int:
    cur = _exec(
        "INSERT INTO scans(ts, source, image_count, image_visibility, payload) VALUES(?,?,?,?,?)",
        (now(), source, image_count, payload.get("image_visibility"), json.dumps(payload)),
    )
    return cur.lastrowid


def recent_scans(limit: int = 10) -> list[dict]:
    rows = _rows("SELECT * FROM scans ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["payload"] = json.loads(r["payload"] or "{}")
    return rows


# ---------- orders ----------

def _order(row: dict | None) -> dict | None:
    if not row:
        return None
    row = dict(row)
    row["data"] = json.loads(row["data"])
    return row


def create_order_if_none_active(mode: str, status: str, data: dict) -> int | None:
    """Atomically create an order unless another order is still active."""
    with _lock:
        placeholders = ",".join("?" * len(ACTIVE_STATUSES))
        existing = _conn.execute(
            f"SELECT id FROM orders WHERE status IN ({placeholders}) LIMIT 1", ACTIVE_STATUSES
        ).fetchone()
        if existing:
            return None
        ts = now()
        cur = _conn.execute(
            "INSERT INTO orders(created_at, updated_at, mode, status, data) VALUES(?,?,?,?,?)",
            (ts, ts, mode, status, json.dumps(data)),
        )
        return cur.lastrowid


def get_order(order_id: int) -> dict | None:
    rows = _rows("SELECT * FROM orders WHERE id=?", (order_id,))
    return _order(rows[0] if rows else None)


def active_order() -> dict | None:
    placeholders = ",".join("?" * len(ACTIVE_STATUSES))
    rows = _rows(
        f"SELECT * FROM orders WHERE status IN ({placeholders}) ORDER BY id DESC LIMIT 1", ACTIVE_STATUSES
    )
    return _order(rows[0] if rows else None)


def recent_orders(limit: int = 8) -> list[dict]:
    return [_order(r) for r in _rows("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,))]


def update_order(order_id: int, status: str | None = None, **data_patch) -> dict:
    with _lock:
        order = get_order(order_id)
        if order is None:
            raise KeyError(order_id)
        data = {**order["data"], **data_patch}
        _conn.execute(
            "UPDATE orders SET status=?, data=?, updated_at=? WHERE id=?",
            (status or order["status"], json.dumps(data), now(), order_id),
        )
        return get_order(order_id)


def transition(order_id: int, from_statuses: tuple, to_status: str) -> bool:
    """Compare-and-set status change; False if the order was not in an expected state."""
    placeholders = ",".join("?" * len(from_statuses))
    cur = _exec(
        f"UPDATE orders SET status=?, updated_at=? WHERE id=? AND status IN ({placeholders})",
        (to_status, now(), order_id, *from_statuses),
    )
    return cur.rowcount == 1
