"""Does LangGraph's parallel tool execution corrupt results on our shared SQLite connection?

No model involved: a tiny graph with just the ToolNode is fed an AIMessage carrying many
parallel tool calls for orders that exist, and every result is checked.

Run: uv run --group spike pytest spikes/langgraph/test_concurrency.py -v -p no:cacheprovider
"""

import contextlib
import json
import sqlite3

import pytest
from langchain_core.messages import AIMessage
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

import spikes.langgraph.run as lg
from support_resolver.store.seed import build_db
from support_resolver.tools import REGISTRY, make_context

EMAIL = "maya.k@example.com"
ORDERS = [f"O-{n}" for n in range(1042, 1048)]
OVERRIDES = {"orders": [{"id": o, "customer_email": EMAIL, "status": "delivered",
                         "delivered_days_ago": 5, "total": 24.99} for o in ORDERS]}
ROUNDS, CALLS_PER_ROUND = 40, 12


def _graph():
    g = StateGraph(MessagesState, context_schema=lg.Deps)
    g.add_node("tools", ToolNode([lg.adapt(n) for n in REGISTRY]))
    g.add_edge(START, "tools")
    return g.compile()


def _run(tmp_path) -> tuple[int, int, list[str]]:
    """Returns (wrong results, total results, sample of wrong results)."""
    db = build_db(tmp_path / "c.db", OVERRIDES)
    conn = sqlite3.connect(db, check_same_thread=False)  # exactly what the spike does
    conn.row_factory = sqlite3.Row
    deps = lg.Deps(make_context(conn, EMAIL, approver=None))
    graph = _graph()
    wrong, total, samples = 0, 0, []
    for r in range(ROUNDS):
        calls = []
        for i in range(CALLS_PER_ROUND):
            name = "get_order" if i % 2 == 0 else "check_refund_eligibility"
            calls.append({"id": f"c{r}-{i}", "name": name, "args": {"order_id": ORDERS[i % len(ORDERS)]}})
        out = graph.invoke({"messages": [AIMessage(content="", tool_calls=calls)]}, context=deps)
        for msg in out["messages"][1:]:
            total += 1
            res = json.loads(msg.content)
            ok = "error" not in res and res.get("order_id") in ORDERS
            if not ok:
                wrong += 1
                if len(samples) < 3:
                    samples.append(json.dumps(res)[:160])
    conn.close()
    return wrong, total, samples


def test_tool_calls_really_run_in_parallel_threads(tmp_path, monkeypatch):
    """Precondition: without this the other two tests prove nothing."""
    import threading
    seen = set()
    real = lg.call_tool

    def spy(*a, **k):
        seen.add(threading.get_ident())
        return real(*a, **k)

    monkeypatch.setattr(lg, "call_tool", spy)
    _run(tmp_path)
    assert len(seen) > 1, "ToolNode ran every call on one thread"


def test_without_lock_results_go_wrong(tmp_path, monkeypatch):
    monkeypatch.setattr(lg, "_DB_LOCK", contextlib.nullcontext())
    wrong, total, samples = _run(tmp_path)
    print(f"\nwithout lock: {wrong}/{total} wrong; e.g. {samples}")
    if wrong == 0:
        pytest.xfail(f"race did not reproduce in {total} calls (it is timing dependent)")
    assert wrong > 0


def test_with_lock_every_result_is_right(tmp_path):
    wrong, total, samples = _run(tmp_path)
    print(f"\nwith lock: {wrong}/{total} wrong")
    assert wrong == 0, samples
