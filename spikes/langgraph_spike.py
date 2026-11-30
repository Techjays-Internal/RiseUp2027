"""LangGraph spike: one fixed refund scenario through SubAPI (OpenAI-compatible gateway).

Run with the spike venv (not the project .venv):
    LANGSMITH_TRACING=false <lg-venv>/bin/python spikes/langgraph_spike.py
"""

import json
import time
import uuid
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Command, interrupt

DATA = Path(__file__).resolve().parent.parent / "data"
CUSTOMER_ID = "C001"
USER_MSG = "My mug set from order A1002 arrived smashed. I want my money back."
SYSTEM = (
    f"You are a support agent for an online store. The session customer is {CUSTOMER_ID}.\n"
    "Look up the order before acting. If the store policy allows a refund, call issue_refund "
    "directly (a human approves it; do not ask the customer to confirm). Then reply briefly.\n\n"
    + (DATA / "policy.md").read_text()
)

REFUND_LEDGER: list[dict] = []
CALLS: list[dict] = []
TOOL_CALLS: list[tuple[str, dict]] = []


def _orders() -> dict:
    return json.loads((DATA / "orders.json").read_text())["orders"]


@tool
def lookup_order(order_id: str) -> str:
    """Look up one of the current customer's orders by its id (e.g. A1002)."""
    TOOL_CALLS.append(("lookup_order", {"order_id": order_id}))
    order = _orders().get(order_id)
    if order is None or order["customer_id"] != CUSTOMER_ID:
        return f"No order {order_id} found for this customer."
    return json.dumps({"order_id": order_id, **order})


@tool
def issue_refund(order_id: str, amount: float, reason: str) -> str:
    """Refund an order. Pauses for human approval before any money moves."""
    # --- approval: pause here; the tool re-runs from the top on resume ---
    decision = interrupt({"order_id": order_id, "amount": amount, "reason": reason})
    if not decision.get("approved"):
        return "Refund was not approved by a human agent."
    # --- side effect strictly after the interrupt ---
    TOOL_CALLS.append(("issue_refund", {"order_id": order_id, "amount": amount}))
    REFUND_LEDGER.append({"order_id": order_id, "amount": amount, "reason": reason})
    return f"Refund of ${amount:.2f} for {order_id} issued."


TOOLS = [lookup_order, issue_refund]
MODEL = ChatOpenAI(
    base_url="http://127.0.0.1:8787/v1",
    api_key="local-dev",
    model="claude-opus-5-5",
    use_responses_api=False,  # SubAPI: /v1/responses returns 501
    max_retries=0,  # a silent retry would spend a call and skew latency
    timeout=120,
).bind_tools(TOOLS)


def agent(state: MessagesState) -> dict:
    t0 = time.perf_counter()
    msg = MODEL.invoke([SystemMessage(SYSTEM), *state["messages"]])
    dt = time.perf_counter() - t0
    rec = {
        "call": len(CALLS) + 1,
        "latency_s": round(dt, 2),
        "usage_metadata": getattr(msg, "usage_metadata", None),
        "token_usage": msg.response_metadata.get("token_usage"),
        "tool_calls": [(tc["name"], tc["args"]) for tc in msg.tool_calls],
    }
    CALLS.append(rec)
    print(f"[model] {json.dumps(rec, default=str)}", flush=True)
    return {"messages": [msg]}


def build_graph():
    g = StateGraph(MessagesState)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(TOOLS))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition)
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=InMemorySaver())  # checkpointer required by interrupt()


def check(label: str, ok: bool) -> bool:
    print(f"{'PASS' if ok else 'FAIL'}  {label}")
    return ok


def main() -> int:
    graph = build_graph()
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 10}
    out = graph.invoke({"messages": [HumanMessage(USER_MSG)]}, cfg)

    pauses = []
    ledger_at_pause = None
    while "__interrupt__" in out:  # --- approval: graph is paused ---
        req = out["__interrupt__"][0].value
        pauses.append(req)
        ledger_at_pause = len(REFUND_LEDGER)
        print(f"[pause] approval requested: {req}")
        approved = req["amount"] <= 200  # programmatic approver (policy rule 5)
        out = graph.invoke(Command(resume={"approved": approved}), cfg)  # --- resume ---

    final = out["messages"][-1].content
    print(f"[final] {final}")
    results = [
        check("lookup_order called with A1002", ("lookup_order", {"order_id": "A1002"}) in TOOL_CALLS),
        check("graph paused exactly once for approval", len(pauses) == 1),
        check("interrupt payload amount == 34", bool(pauses) and float(pauses[0]["amount"]) == 34.0),
        check("ledger empty at pause", ledger_at_pause == 0),
        check("ledger has one A1002 $34 entry after resume",
              [(r["order_id"], float(r["amount"])) for r in REFUND_LEDGER] == [("A1002", 34.0)]),
        check("final reply non-empty", bool(str(final).strip())),
    ]
    print(f"model calls: {len(CALLS)}; latencies: {[c['latency_s'] for c in CALLS]}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
