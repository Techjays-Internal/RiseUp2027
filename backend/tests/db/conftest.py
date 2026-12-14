"""Fixtures for tests that need PostgreSQL.

Each test gets its own empty database on the server at DATABASE_URL and
drops it afterwards, so tests never see the development data and never
see each other's. When no server answers, the tests are skipped and the
reason is printed: start one with `make db`.
"""

from collections.abc import Iterator
import uuid

import psycopg
from psycopg import conninfo
from psycopg import sql
import pytest

from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    connection,
)
from utility_driven_rag_agent.gathering.infrastructure.postgres import (
    migrations,
)
from utility_driven_rag_agent.runtime import settings


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "tests/db/" in item.nodeid.replace("\\", "/"):
            item.add_marker(pytest.mark.db)


@pytest.fixture(scope="session")
def server_url() -> str:
    url = settings.Settings().database_url
    try:
        connection.connect(url).close()
    except connection.DatabaseUnavailableError as error:
        pytest.skip(f"NO DATABASE, db tests skipped: {error}")
    return url


@pytest.fixture
def empty_database_url(server_url: str) -> Iterator[str]:
    name = f"test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(server_url, autocommit=True) as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name))
        )
        try:
            yield conninfo.make_conninfo(server_url, dbname=name)
        finally:
            admin.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(
                    sql.Identifier(name)
                )
            )


@pytest.fixture
def empty_database(empty_database_url: str) -> Iterator[connection.Connection]:
    with connection.connect(empty_database_url) as database:
        yield database


@pytest.fixture
def database(
    empty_database: connection.Connection,
) -> connection.Connection:
    """A database with every migration applied."""
    migrations.apply(empty_database)
    return empty_database
