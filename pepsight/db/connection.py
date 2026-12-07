import os
from collections.abc import Callable
from typing import Any

import psycopg

from pepsight.harness.retry import call_with_retries

STATEMENT_TIMEOUT_MS = 15_000
CONNECT_TIMEOUT_S = 10
CONNECT_ATTEMPTS = 3


def connect() -> psycopg.Connection:
    return psycopg.connect(
        host=os.environ["DATABASE_HOST"],
        port=os.getenv("DATABASE_PORT", "5432"),
        dbname=os.environ["DATABASE_NAME"],
        user=os.environ["DATABASE_USER"],
        password=os.environ["DATABASE_PASS"],
        connect_timeout=CONNECT_TIMEOUT_S,
        autocommit=True,
        options=(
            "-c default_transaction_read_only=on "
            f"-c statement_timeout={STATEMENT_TIMEOUT_MS}"
        ),
    )


class Database:
    """A read-only connection that reconnects, with retries, after it drops."""

    def __init__(
        self,
        factory: Callable[[], psycopg.Connection] = connect,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._factory = factory
        self._sleep = sleep
        self._conn: psycopg.Connection | None = None

    def connection(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            options = {"sleep": self._sleep} if self._sleep else {}
            self._conn = call_with_retries(
                self._factory,
                retry_on=(psycopg.OperationalError,),
                attempts=CONNECT_ATTEMPTS,
                **options,
            )
        return self._conn

    def cursor(self) -> psycopg.Cursor:
        return self.connection().cursor()

    def execute(self, sql: str, *args: Any) -> psycopg.Cursor:
        return self.connection().execute(sql, *args)

    def close(self) -> None:
        if self._conn is not None and not self._conn.closed:
            self._conn.close()

    def __enter__(self) -> "Database":
        self.connection()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
