"""SQLite-backed TrackerRepository (stdlib sqlite3, dates stored as ISO text)."""
import sqlite3
from datetime import date
from pathlib import Path

from standup_copilot.domain.entities.extraction import ItemType
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.repositories.tracker_repository import TrackerRepository

_COLUMNS = (
    "id", "type", "summary", "owner", "due_date", "state",
    "first_seen", "last_seen", "source_quote", "meeting_date",
    "closed_on", "closed_by", "closed_quote", "proposed_close", "proposed_on",
)
_SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY,
    type TEXT NOT NULL,
    summary TEXT NOT NULL,
    owner TEXT NOT NULL,
    due_date TEXT,
    state TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    source_quote TEXT NOT NULL,
    meeting_date TEXT NOT NULL,
    closed_on TEXT,
    closed_by TEXT,
    closed_quote TEXT NOT NULL DEFAULT '',
    proposed_close TEXT NOT NULL DEFAULT '',
    proposed_on TEXT
)
"""
# Trackers created before closures were recorded: add the columns, and credit
# their already-resolved items to the agent (the only thing that could close them
# then), dated to the meeting that closed them.
_ADDED_COLUMNS = (("closed_on", "TEXT"), ("closed_by", "TEXT"),
                  ("closed_quote", "TEXT NOT NULL DEFAULT ''"))
# Trackers created before closes needed the owner's OK (no backfill needed).
_PROPOSAL_COLUMNS = (("proposed_close", "TEXT NOT NULL DEFAULT ''"), ("proposed_on", "TEXT"))


def _row_to_item(row: sqlite3.Row) -> TrackerItem:
    data = dict(row)
    for key in ("first_seen", "last_seen", "meeting_date"):
        data[key] = date.fromisoformat(data[key])
    for key in ("closed_on", "proposed_on"):
        data[key] = date.fromisoformat(data[key]) if data[key] else None
    return TrackerItem(**data)


def _params(item: TrackerItem, id: int | None) -> tuple:
    return (
        id, item.type, item.summary, item.owner, item.due_date, item.state,
        item.first_seen.isoformat(), item.last_seen.isoformat(),
        item.source_quote, item.meeting_date.isoformat(),
        item.closed_on.isoformat() if item.closed_on else None, item.closed_by,
        item.closed_quote, item.proposed_close,
        item.proposed_on.isoformat() if item.proposed_on else None,
    )


class SqliteTrackerRepository(TrackerRepository):
    def __init__(self, path: str | Path) -> None:
        target = str(path)
        if target != ":memory:":
            Path(target).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(target)
        self._conn.row_factory = sqlite3.Row
        self._conn.create_function(
            "py_lower", 1, lambda s: s.lower() if s is not None else None,
            deterministic=True,
        )
        with self._conn:
            self._conn.execute(_SCHEMA)
            have = {r["name"] for r in self._conn.execute("PRAGMA table_info(items)")}
            missing = [(n, t) for n, t in _ADDED_COLUMNS if n not in have]
            for name, kind in missing:
                self._conn.execute(f"ALTER TABLE items ADD COLUMN {name} {kind}")
            if missing:
                self._conn.execute(
                    "UPDATE items SET closed_on = last_seen, closed_by = 'agent' "
                    "WHERE state = 'resolved' AND closed_on IS NULL")
            for name, kind in _PROPOSAL_COLUMNS:
                if name not in have:
                    self._conn.execute(f"ALTER TABLE items ADD COLUMN {name} {kind}")

    def close(self) -> None:
        self._conn.close()

    def get(self, id: int) -> TrackerItem | None:
        row = self._conn.execute("SELECT * FROM items WHERE id = ?", (id,)).fetchone()
        return _row_to_item(row) if row else None

    def search(
        self, query: str, type: ItemType | None = None, limit: int = 10
    ) -> list[TrackerItem]:
        q = query.lower()
        sql = (
            "SELECT * FROM items WHERE "
            "(instr(py_lower(summary), ?) > 0 OR instr(py_lower(owner), ?) > 0)"
        )
        args: list = [q, q]
        if type is not None:
            sql += " AND type = ?"
            args.append(type)
        sql += " ORDER BY id LIMIT ?"
        args.append(limit)
        return [_row_to_item(r) for r in self._conn.execute(sql, args)]

    def list_open(self, type: ItemType | None = None) -> list[TrackerItem]:
        sql = "SELECT * FROM items WHERE state = 'open'"
        args: list = []
        if type is not None:
            sql += " AND type = ?"
            args.append(type)
        return [_row_to_item(r) for r in self._conn.execute(sql + " ORDER BY id", args)]

    def add(self, item: TrackerItem) -> int:
        placeholders = ", ".join("?" * len(_COLUMNS))
        try:
            with self._conn:
                cur = self._conn.execute(
                    f"INSERT INTO items ({', '.join(_COLUMNS)}) VALUES ({placeholders})",
                    _params(item, item.id),
                )
        except sqlite3.IntegrityError as e:
            raise ValueError(f"item id {item.id} already exists") from e
        assert cur.lastrowid is not None
        return cur.lastrowid

    def save(self, item: TrackerItem) -> None:
        if item.id is None:
            raise KeyError(item.id)
        with self._conn:
            cur = self._conn.execute(
                "UPDATE items SET type=?, summary=?, owner=?, due_date=?, state=?, "
                "first_seen=?, last_seen=?, source_quote=?, meeting_date=?, "
                "closed_on=?, closed_by=?, closed_quote=?, proposed_close=?, proposed_on=? "
                "WHERE id=?",
                _params(item, None)[1:] + (item.id,),
            )
        if cur.rowcount == 0:
            raise KeyError(item.id)

    def seed(self, items: list[TrackerItem]) -> None:
        if any(item.id is None for item in items):
            raise ValueError("seed items must have ids")
        placeholders = ", ".join("?" * len(_COLUMNS))
        with self._conn:  # one transaction: all rows or none
            self._conn.executemany(
                f"INSERT OR REPLACE INTO items ({', '.join(_COLUMNS)}) VALUES ({placeholders})",
                [_params(i, i.id) for i in items],
            )

    def all(self) -> list[TrackerItem]:
        return [_row_to_item(r) for r in self._conn.execute("SELECT * FROM items ORDER BY id")]
