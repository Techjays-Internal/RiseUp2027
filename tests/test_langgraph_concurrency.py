"""LangGraph runs parallel tool calls on worker threads over one shared SQLite connection.

No model involved: a tiny graph with just the ToolNode is fed an AIMessage carrying many parallel
tool calls for orders that exist, and every result is checked. call_tool's lock (see
test_tools.py for the case without it) must keep every result right.
"""

import json
import threading

from langchain_core.messages import AIMessage
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode

import support_resolver.agent.agent_langgraph as lg
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import ToolContext, make_context

EMAIL = "maya.k@example.com"
ORDERS = [f"O-{n}" for n in range(1042, 1048)]
OVERRIDES = {"orders": [{"id": o, "customer_email": EMAIL, "status": "delivered",
                         "delivered_days_ago": 5, "total": 24.99} for o in ORDERS]}
ROUNDS, CALLS_PER_ROUND = 40, 12


def _graph():
    g = StateGraph(MessagesState, context_schema=ToolContext)
    g.add_node("tools", ToolNode(lg.lc_tools()))
    g.add_edge(START, "tools")
    return g.compile()


def _run(tmp_path) -> tuple[int, int, list[str]]:
    """Returns (wrong results, total results, sample of wrong results)."""
    conn = connect(build_db(tmp_path / "c.db", OVERRIDES))
    ctx = make_context(conn, EMAIL, approver=None)

    class NoCount(dict):  # repeats are deliberate here; loop detection is tested elsewhere
        def __setitem__(self, key, value):
            pass

    ctx.call_counts = NoCount()
    graph = _graph()
    wrong, total, samples = 0, 0, []
    for r in range(ROUNDS):
        calls = []
        for i in range(CALLS_PER_ROUND):
            name = "get_order" if i % 2 == 0 else "check_refund_eligibility"
            calls.append({"id": f"c{r}-{i}", "name": name, "args": {"order_id": ORDERS[i % len(ORDERS)]}})
        out = graph.invoke({"messages": [AIMessage(content="", tool_calls=calls)]}, context=ctx)
        for msg in out["messages"][1:]:
            total += 1
            res = json.loads(msg.content)
            if "error" in res or res.get("order_id") not in ORDERS:
                wrong += 1
                if len(samples) < 3:
                    samples.append(json.dumps(res)[:160])
    conn.close()
    return wrong, total, samples


def test_tool_calls_really_run_in_parallel_threads(tmp_path, monkeypatch):
    """Precondition: without this the other test proves nothing."""
    seen = set()
    real = lg.call_tool

    def spy(*a, **k):
        seen.add(threading.get_ident())
        return real(*a, **k)

    monkeypatch.setattr(lg, "call_tool", spy)
    _run(tmp_path)
    assert len(seen) > 1, "ToolNode ran every call on one thread"


def test_every_result_is_right(tmp_path):
    wrong, total, samples = _run(tmp_path)
    assert total == ROUNDS * CALLS_PER_ROUND
    assert wrong == 0, samples
