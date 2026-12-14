"""Live end-to-end check through SubAPI. Run with: uv run pytest -m live"""

import urllib.request
from dataclasses import replace
from pathlib import Path

import pytest

from support_resolver.cli import load_input, make_client
from support_resolver.agent.agent_langgraph import run_ticket_langgraph
from support_resolver.agent.loop_raw import run_ticket
from support_resolver.config import load_settings
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import make_context
from support_resolver.trace.tracer import Tracer

ROOT = Path(__file__).resolve().parents[1]


def _subapi_up(base_url: str) -> bool:
    try:
        with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=3):
            return True
    except Exception:
        return False


@pytest.mark.live
def test_live_refund_in_window(tmp_path):
    settings = load_settings(str(ROOT / ".env"))
    if not _subapi_up(settings.base_url):
        pytest.skip(f"model endpoint not reachable at {settings.base_url} (start SubAPI first)")
    ticket, overrides = load_input(ROOT / "examples/tickets/refund-in-window.json")
    conn = connect(build_db(tmp_path / "live.db", overrides))
    result = run_ticket(ticket, make_context(conn, ticket["from"], None), settings, make_client(settings),
                        Tracer("live", tmp_path, model=settings.model))
    refunds = conn.execute("SELECT order_id, amount FROM refunds").fetchall()
    conn.close()
    assert result.outcome == "refunded"
    assert [tuple(r) for r in refunds] == [("O-1042", 24.99)]


@pytest.mark.live
def test_live_langgraph_refund_in_window(tmp_path):
    settings = load_settings(str(ROOT / ".env"))
    if not _subapi_up(settings.base_url):
        pytest.skip(f"model endpoint not reachable at {settings.base_url} (start SubAPI first)")
    ticket, overrides = load_input(ROOT / "examples/tickets/refund-in-window.json")
    conn = connect(build_db(tmp_path / "live.db", overrides))
    result = run_ticket_langgraph(ticket, make_context(conn, ticket["from"], None), settings,
                                  Tracer("live-lg", tmp_path, model=settings.model))
    refunds = conn.execute("SELECT order_id, amount FROM refunds").fetchall()
    conn.close()
    assert result.outcome == "refunded"
    assert [tuple(r) for r in refunds] == [("O-1042", 24.99)]


@pytest.mark.live
def test_live_web_chat_turn(tmp_path):
    from support_resolver.web.service import ChatService
    from support_resolver.web import appdb

    settings = load_settings(str(ROOT / ".env"))
    if not _subapi_up(settings.base_url):
        pytest.skip(f"model endpoint not reachable at {settings.base_url} (start SubAPI first)")
    settings = replace(settings, runs_dir=tmp_path / "runs")
    service = ChatService(tmp_path / "web", settings)
    try:
        customer = service.customers()[0]
        session = appdb.open_session_for(service.app_path, customer["id"], customer["email"], service._now())
        service.post_message(session["id"], "What is your refund window?")
        service.run_turn(session["id"])
        messages = appdb.messages_after(service.app_path, session["id"], 0)
        reply = [m for m in messages if m["role"] == "agent"][-1]["text"]
        assert appdb.get_session(service.app_path, session["id"])["state"] == "active"
        assert "30" in reply
        trace = tmp_path / "runs" / "web" / f"{messages[-1]['run_id']}.jsonl"
        assert '"outcome": "replied_only"' in trace.read_text()
    finally:
        service.shutdown()
