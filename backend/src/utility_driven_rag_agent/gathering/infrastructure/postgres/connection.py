"""Opening a connection to the database from its URL."""

from typing import Any

import psycopg
from psycopg import conninfo
from psycopg import rows

# A connection whose rows are dictionaries, column name to value.
Connection = psycopg.Connection[dict[str, Any]]


class DatabaseUnavailableError(Exception):
    """No database answered at the configured URL."""


def described(url: str) -> str:
    """Where a database URL points, as host:port/name. Never the password."""
    where = conninfo.conninfo_to_dict(url)
    return f"{where.get('host')}:{where.get('port')}/{where.get('dbname')}"


def connect(url: str, *, read_only: bool = False) -> Connection:
    """Opens a connection whose rows are dictionaries.

    Statements run in a transaction until `commit()`, as psycopg does by
    default: a failed batch leaves nothing behind.

    Args:
        url: The database URL.
        read_only: For retrieval. Each statement then runs on its own,
            and the server refuses any write on this connection.

    Raises:
        DatabaseUnavailableError: When nothing answers. The message names
            the host and database, never the password.
    """
    try:
        opened = psycopg.Connection[dict[str, Any]].connect(
            url, row_factory=rows.dict_row, autocommit=read_only
        )
    except psycopg.OperationalError as error:
        raise DatabaseUnavailableError(
            f"No database at {described(url)}. Start one with `make db`. "
            f"({error})"
        ) from error
    if read_only:
        # A session default, not psycopg's `read_only`: that one applies
        # only to transactions psycopg opens, and with autocommit it
        # opens none.
        opened.execute("SET default_transaction_read_only = on")
    return opened
