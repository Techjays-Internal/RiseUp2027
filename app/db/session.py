from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.db.models import Base


def make_engine(url: str):
    # timeout=10: if another user is writing (SQLite locks the file), wait up to 10 s instead of failing.
    connect_args = {"check_same_thread": False, "timeout": 10} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args)
    if engine.url.get_backend_name() == "sqlite" and engine.url.database not in (None, "", ":memory:"):
        # A fresh git clone has no data/ folder (the .db file is git-ignored): create it.
        Path(engine.url.database).parent.mkdir(parents=True, exist_ok=True)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _fk_on(dbapi_conn, _):  # SQLite needs FK enforcement switched on
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
    return engine


@lru_cache
def get_engine():
    return make_engine(get_settings().database_url)


@lru_cache
def get_sessionmaker() -> sessionmaker:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def init_db(engine=None) -> None:
    Base.metadata.create_all(engine or get_engine())


@contextmanager
def session_scope(factory: sessionmaker | None = None):
    session: Session = (factory or get_sessionmaker())()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
