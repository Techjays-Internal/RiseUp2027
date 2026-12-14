"""Brings the database schema up to date.

    make migrate

Applies the numbered SQL files of
`gathering/infrastructure/postgres/migrations/` that were not applied
yet. Safe to run again: it then does nothing.
"""

import sys

from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    migrations,
)
from utility_driven_rag_agent.runtime import settings


def main() -> None:
    """Applies pending migrations and prints what it did."""
    config = settings.load()
    try:
        database = connection.connect(config.database_url)
    except connection.DatabaseUnavailableError as error:
        sys.exit(str(error))
    with database:
        applied = migrations.apply(database)
        total = database.execute(
            "SELECT count(*) AS n FROM schema_migrations"
        ).fetchone()
    for name in applied:
        print(f"applied  {name}")
    print(
        f"{len(applied)} applied now, "
        f"{total['n'] if total else 0} applied in all."
    )


if __name__ == "__main__":
    main()
