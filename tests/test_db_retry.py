"""Postgres timeouts come from env; a DjangoStore read retries once.

No running Postgres is needed: the settings file is run on its own and
the queries and the connection are faked.
"""

import datetime as dt
import os
import runpy
from pathlib import Path
from types import SimpleNamespace

import django
import dotenv
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.db import OperationalError, ProgrammingError  # noqa: E402

from agent.tools import ToolContext, run_tool  # noqa: E402
from weather import store  # noqa: E402

DAY = dt.date(2025, 5, 1)
SETTINGS = Path(__file__).resolve().parent.parent / "config" / "settings.py"


def _database(monkeypatch, **env):
    # Ignore a local .env so only the env set here counts.
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *_a, **_k: False)
    for name in ("DB_CONNECT_TIMEOUT_S", "DB_STATEMENT_TIMEOUT_MS"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return runpy.run_path(str(SETTINGS))["DATABASES"]["default"]


def test_database_timeouts_default_when_env_is_unset(monkeypatch):
    db = _database(monkeypatch)
    assert db["OPTIONS"] == {"connect_timeout": 5, "options": "-c statement_timeout=30000"}
    assert db["CONN_HEALTH_CHECKS"] is True


def test_database_timeouts_follow_env(monkeypatch):
    db = _database(monkeypatch, DB_CONNECT_TIMEOUT_S="2", DB_STATEMENT_TIMEOUT_MS="1500")
    assert db["OPTIONS"] == {"connect_timeout": 2, "options": "-c statement_timeout=1500"}


class _Rows:
    """Stands in for Model.objects.

    Each filter() call raises or returns the next outcome.
    """

    def __init__(self, events, outcomes):
        self.events, self.outcomes = events, list(outcomes)

    def filter(self, **_kwargs):
        self.events.append("query")
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return self

    def order_by(self, *_fields):
        return self

    def first(self):
        return SimpleNamespace(target_date=DAY, values=lambda: {"tmax": 33.0})


@pytest.fixture
def events(monkeypatch):
    """What the store did, in order: queries, closes and pauses."""
    log = []
    monkeypatch.setattr(store, "connection", SimpleNamespace(close=lambda: log.append("close")))
    monkeypatch.setattr(store.time, "sleep", lambda s: log.append(f"sleep {s}"))
    return log


def _snapshots(monkeypatch, events, *outcomes):
    monkeypatch.setattr(
        store, "ForecastSnapshot", SimpleNamespace(objects=_Rows(events, outcomes))
    )
    return store.DjangoStore(location=SimpleNamespace(name="Chennai"))


def test_read_is_retried_once_after_operational_error(monkeypatch, events, caplog):
    db = _snapshots(monkeypatch, events, OperationalError("server closed the connection"), "ok")
    assert db.first_day() == DAY
    assert events == ["query", "close", "sleep 0.5", "query"]
    assert "first_day failed; retrying once" in caplog.text
    # The traceback is kept.
    assert "server closed the connection" in caplog.text


def test_second_failure_propagates(monkeypatch, events):
    db = _snapshots(monkeypatch, events, OperationalError("still down"))
    with pytest.raises(OperationalError):
        db.forecast(DAY, 1, DAY - dt.timedelta(days=1))
    assert events == ["query", "close", "sleep 0.5", "query"]


def test_other_database_errors_are_not_retried(monkeypatch, events):
    db = _snapshots(monkeypatch, events, ProgrammingError("no such column"))
    with pytest.raises(ProgrammingError):
        db.first_day()
    assert events == ["query"]


def test_nested_read_still_makes_two_tries_only(monkeypatch, events):
    db = _snapshots(monkeypatch, events, OperationalError("still down"))
    with pytest.raises(OperationalError):
        db.nearest(DAY, 1, DAY - dt.timedelta(days=1), k=5)
    assert events.count("query") == 2


def test_tool_reports_a_database_that_stays_down(monkeypatch, events):
    actuals = _Rows(events, [OperationalError("connection refused")])
    monkeypatch.setattr(store, "DailyActual", SimpleNamespace(objects=actuals))
    ctx = ToolContext(store.DjangoStore(location=SimpleNamespace()), DAY, allow_live_fetch=False)
    monkeypatch.setattr(store.DjangoStore, "first_day", lambda _self: DAY - dt.timedelta(days=99))
    result, is_error, _ = run_tool(ctx, "get_past_errors", {"lead_days": 1, "window_days": 30})
    assert is_error
    assert "failed unexpectedly" in result["error"]
    assert "connection refused" not in result["error"]
    assert events == ["query", "close", "sleep 0.5", "query"]
