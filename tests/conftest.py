import os
import tempfile

# Point the app at a throw-away test database BEFORE anything reads settings.
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test_app.db".replace("\\", "/")
os.environ["CHECKPOINT_DB"] = f"{_tmp}/test_checkpoints.db"  # chat memory, never data/
# Tests never call a real LLM; a dummy key means they pass on a fresh clone without .env.
os.environ["ANTHROPIC_API_KEY"] = "test-dummy-key"
os.environ["LLM_PROVIDER"] = "anthropic"

import pytest  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import session as dbs  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.seed import seed  # noqa: E402

for _f in (get_settings, dbs.get_engine, dbs.get_sessionmaker):
    _f.cache_clear()


@pytest.fixture
def db():
    """Fresh in-memory seeded database per test (service-layer tests)."""
    engine = dbs.make_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as s:
        seed(s)
        s.commit()
    session = factory()
    yield session
    session.close()


@pytest.fixture
def app_db():
    """Reset the app's (file) test database to fresh demo data. Used by agent tests."""
    engine = dbs.get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with dbs.session_scope() as s:
        seed(s)
    yield
