"""Schema baseline + forward-only migrations.

Version 0 is ``core/sql/schema.sql`` (idempotent DDL owned by M00). Every file in
``migrations/`` named ``NNNN_<name>.sql`` moves the schema to version ``NNNN``. The applied
version is recorded in ``schema_version``. A database whose version is newer than the
newest migration in this build refuses to open (no downgrades).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import telltale_core
from telltale_server.storage.errors import SchemaVersionError, StorageError

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_NAME_RE = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")

VERSION_TABLE = """
CREATE TABLE IF NOT EXISTS schema_version (
    version     INTEGER PRIMARY KEY,
    name        VARCHAR NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL
)
"""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path

    def sql(self) -> str:
        return self.path.read_text(encoding="utf-8")


def core_schema_path() -> Path:
    """``core/sql/schema.sql`` next to the installed ``telltale_core`` package."""
    pkg = Path(telltale_core.__file__).resolve().parent  # core/src/telltale_core
    path = pkg.parent.parent / "sql" / "schema.sql"
    if not path.is_file():
        raise StorageError(f"core schema not found at {path} (is telltale-core installed?)")
    return path


def available_migrations(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    out: list[Migration] = []
    for path in sorted(directory.glob("*.sql")):
        m = _NAME_RE.match(path.name)
        if not m:
            raise StorageError(f"bad migration file name: {path.name} (want NNNN_name.sql)")
        out.append(Migration(int(m.group(1)), m.group(2), path))
    versions = [m.version for m in out]
    if len(set(versions)) != len(versions) or 0 in versions:
        raise StorageError("migration versions must be unique and start at 0001")
    return out


def latest_version(directory: Path = MIGRATIONS_DIR) -> int:
    migrations = available_migrations(directory)
    return migrations[-1].version if migrations else 0


def current_version(con: Any) -> int | None:
    """Applied schema version, or None for a database without a version table."""
    exists = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'schema_version'"
    ).fetchone()[0]
    if not exists:
        return None
    row = con.execute("SELECT max(version) FROM schema_version").fetchone()
    return int(row[0]) if row and row[0] is not None else None


def migrate(
    con: Any, *, target: int | None = None, directory: Path = MIGRATIONS_DIR
) -> tuple[int | None, int]:
    """Bring ``con`` to ``target`` (default: latest). Returns ``(from_version, to_version)``.

    Raises ``SchemaVersionError`` when the database is newer than this build.
    """
    migrations = available_migrations(directory)
    newest = migrations[-1].version if migrations else 0
    target = newest if target is None else target
    before = current_version(con)
    if before is not None and before > newest:
        raise SchemaVersionError(
            f"database schema version {before} is newer than this build supports "
            f"(max {newest}); upgrade Telltale or point storage.url at another file"
        )
    now = datetime.now(UTC)
    con.execute("BEGIN TRANSACTION")
    try:
        con.execute(VERSION_TABLE)
        if before is None:
            con.execute(core_schema_path().read_text(encoding="utf-8"))
            con.execute(
                "INSERT INTO schema_version VALUES (0, 'core_schema', ?) ON CONFLICT DO NOTHING",
                [now],
            )
            before_applied = 0
        else:
            before_applied = before
        for mig in migrations:
            if before_applied < mig.version <= target:
                con.execute(mig.sql())
                con.execute(
                    "INSERT INTO schema_version VALUES (?, ?, ?)", [mig.version, mig.name, now]
                )
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return before, max(before_applied, min(target, newest))
