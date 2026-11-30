"""SQLite ReminderLog: one row per sent reminder key."""
import sqlite3
from datetime import datetime
from pathlib import Path

from standup_copilot.domain.repositories.reminder_log import ReminderLog


class SqliteReminderLog(ReminderLog):
    def __init__(self, path: Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path))
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS sent (key TEXT PRIMARY KEY, at TEXT NOT NULL)")

    def was_sent(self, key: str) -> bool:
        return self._conn.execute("SELECT 1 FROM sent WHERE key = ?", (key,)).fetchone() is not None

    def mark_sent(self, key: str, at: datetime) -> None:
        with self._conn:
            self._conn.execute("INSERT OR IGNORE INTO sent (key, at) VALUES (?, ?)",
                               (key, at.isoformat()))

    def last_sent(self, kind: str) -> datetime | None:
        prefix = kind.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + ":%"
        row = self._conn.execute(
            "SELECT at FROM sent WHERE key LIKE ? ESCAPE '\\' ORDER BY at DESC LIMIT 1",
            (prefix,)).fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def close(self) -> None:
        self._conn.close()
