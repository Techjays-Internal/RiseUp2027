"""Schema migrations: numbered SQL files, each applied once.

    migrations/0001_source_mail.sql
    migrations/0002_....sql

A table, `schema_migrations`, records the files that were applied and a
checksum of each. Applying again does nothing. A file that was changed
after it was applied is an error: write a new file instead.
"""

import hashlib
from importlib import resources

import pydantic

from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)

_PACKAGE = "utility_driven_rag_agent.gathering.infrastructure.postgres"
# Any fixed number: only one process migrates a database at a time.
_LOCK = 1217_2005


class Migration(pydantic.BaseModel, frozen=True):
    """One numbered SQL file."""

    version: str
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        """The sha256 of the file's text."""
        return hashlib.sha256(self.sql.encode()).hexdigest()


class ChangedMigrationError(Exception):
    """A migration that was already applied has different text now."""


def available() -> list[Migration]:
    """Returns the migration files, in order."""
    folder = resources.files(_PACKAGE) / "migrations"
    found = [
        Migration(
            version=entry.name.split("_", 1)[0],
            name=entry.name.removesuffix(".sql"),
            sql=entry.read_text("utf-8"),
        )
        for entry in folder.iterdir()
        if entry.name.endswith(".sql")
    ]
    return sorted(found, key=lambda migration: migration.version)


def apply(database: connection.Connection) -> list[str]:
    """Applies every migration that was not applied yet.

    All of it happens in one transaction: either the database is fully
    up to date afterwards, or nothing changed.

    Returns:
        The names of the migrations applied by this call.

    Raises:
        ChangedMigrationError: When an applied migration's file changed.
    """
    applied: list[str] = []
    with database.transaction():
        database.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK,))
        database.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version    text PRIMARY KEY,
                name       text NOT NULL,
                checksum   text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )
        known = {
            str(row["version"]): str(row["checksum"])
            for row in database.execute(
                "SELECT version, checksum FROM schema_migrations"
            )
        }
        for migration in available():
            before = known.get(migration.version)
            if before is not None:
                if before != migration.checksum:
                    raise ChangedMigrationError(
                        f"{migration.name} was applied with other text. "
                        "Add a new migration instead of editing this one."
                    )
                continue
            # No parameters: the file's text is sent as it is.
            database.execute(migration.sql.encode())
            database.execute(
                "INSERT INTO schema_migrations (version, name, checksum) "
                "VALUES (%s, %s, %s)",
                (migration.version, migration.name, migration.checksum),
            )
            applied.append(migration.name)
    return applied
