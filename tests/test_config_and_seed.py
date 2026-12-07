"""Settings parsing and the deterministic seed."""

import sqlite3

from support_agent.config import _env, get_settings
from support_agent.store.database import SCHEMA_VERSION, schema_version
from support_agent.store.seed import CLAIM_ORDERS, ORDERS, SCENARIO_ORDERS, ensure_db, seed

from .conftest import TODAY


def test_env_strips_inline_comments(monkeypatch):
    monkeypatch.setenv("AGENT_MODEL", "claude/haiku   # cheap model")
    assert _env("AGENT_MODEL", "x") == "claude/haiku"
    monkeypatch.setenv("AGENT_MODEL", "  ")
    assert _env("AGENT_MODEL", "fallback") == "fallback"


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("MAX_STEPS", "7")
    monkeypatch.setenv("LLM_BASE_URL", "http://example.test/v1/")
    s = get_settings()
    assert s.max_steps == 7 and s.llm_base_url == "http://example.test/v1"


def test_seed_is_deterministic(tmp_path):
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    seed(a, TODAY)
    seed(b, TODAY)
    dump = lambda p: list(sqlite3.connect(p).iterdump())  # noqa: E731
    assert dump(a) == dump(b)


def test_seed_has_every_scenario_order(tmp_path):
    db = tmp_path / "s.db"
    seed(db, TODAY, filler=False)
    ids = {r[0] for r in sqlite3.connect(db).execute("SELECT id FROM orders")}
    assert ids == {o[0] for o in ORDERS} | {o[0] for o in SCENARIO_ORDERS} | {o[0] for o in CLAIM_ORDERS}


def test_scenario_data_for_each_skill(tmp_path):
    db = tmp_path / "s.db"
    seed(db, TODAY, filler=False)
    conn = sqlite3.connect(db)
    q = lambda sql: conn.execute(sql).fetchall()  # noqa: E731
    assert q("SELECT status, delivered_on FROM orders WHERE id = 'A1010'") == [("placed", None)]
    assert q("SELECT status, eta FROM shipments WHERE order_id = 'A1013'") == [("in_transit", "2026-11-26")]
    assert q("SELECT count(*) FROM payments WHERE order_id = 'A1015' AND status = 'captured'") == [(2,)]
    assert q("SELECT count(*) FROM payments WHERE order_id = 'A1012'") == [(0,)]  # COD, not delivered yet
    assert q("SELECT action, status FROM actions WHERE order_id = 'A1018'") == [("refund", "pending_approval")]
    assert q("SELECT count(*) FROM orders WHERE status = 'delivered' AND id NOT IN "
             "(SELECT order_id FROM shipments)") == [(0,)]


def test_ensure_db_does_not_overwrite(tmp_path):
    db = tmp_path / "s.db"
    seed(db, TODAY, filler=False)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO actions (run_id, order_id, action, reason, rule_ids) VALUES ('r','A1001','exchange','defective','R4')")
    conn.commit()
    conn.close()
    ensure_db(db, TODAY)
    assert sqlite3.connect(db).execute("SELECT count(*) FROM actions WHERE run_id = 'r'").fetchone()[0] == 1


def test_ensure_db_rebuilds_an_older_schema(tmp_path):
    db = tmp_path / "old.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE orders (id TEXT)")  # a week 1 store: user_version 0
    conn.commit()
    conn.close()
    ensure_db(db, TODAY)
    assert schema_version(db) == SCHEMA_VERSION
    assert sqlite3.connect(db).execute("SELECT count(*) FROM shipments").fetchone()[0] > 0
