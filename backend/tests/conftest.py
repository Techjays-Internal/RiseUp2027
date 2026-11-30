import pytest

from app.coverage import db, seed


@pytest.fixture()
def conn():
    """Fresh, deterministically-seeded DB connection per test. seed.seed()
    drops and recreates every table, so each test starts from identical data
    regardless of execution order — that determinism is what lets the golden
    LLM fixture below assert exact so_id ordering."""
    seed.seed()
    connection = db.get_connection()
    yield connection
    connection.close()
