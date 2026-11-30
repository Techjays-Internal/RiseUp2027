"""Framework spike: the same loop on LangGraph, with one tool.

    pip install -r spikes/requirements-spike.txt
    python -m spikes.langgraph_spike

Kept to the playbook's spike size: the loop plus one tool (read_document), same model
route as the main agent. Used only to compare frameworks; the submitted agent is ADK.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Callable, TypedDict

from langgraph.graph import END, StateGraph

from opslens_agent.gateway_llm import parse_reply
from opslens_agent.llm import LLMError, chat, load_env
from opslens_agent.tools import Toolbox, ToolError

QUESTION = "According to the documents, how many minutes of CS Rep time does one order status request take?"
DOCS = ["policy-complaints.md", "purchasing-handbook.md", "sop-customer-onboarding.md", "sop-invoice-disputes.md",
        "sop-order-status.md", "sop-quotes.md", "sop-returns.md", "sop-supplier-confirmations.md"]
SYSTEM = f"""You answer questions about a company using its documents. Documents: {', '.join(DOCS)}.
Reply with ONE JSON object and nothing else.
- To read a document: {{"tool": "read_document", "args": {{"name": "<file name>"}}}}
- To finish: {{"final": {{"answer": "...", "minutes": number or null, "source": "file name"}}}}"""
MAX_STEPS = 6


class State(TypedDict):
    messages: list[dict]
    steps: int
    action: dict | None
    trace: list[dict]


def build(chat_fn: Callable = chat, company_dir: str = "data/brightline"):
    box = Toolbox(company_dir)

    def model(state: State) -> State:
        r = chat_fn(state["messages"])
        try:
            action = parse_reply(r["text"])
        except ValueError:
            action = {"final": {"answer": r["text"], "minutes": None, "source": None}}
        state["trace"].append({"type": "model_call", "latency_ms": r.get("latency_ms"),
                               "prompt_tokens": r.get("prompt_tokens"), "completion_tokens": r.get("completion_tokens")})
        return {**state, "steps": state["steps"] + 1, "action": action,
                "messages": state["messages"] + [{"role": "assistant", "content": r["text"]}]}

    def tool(state: State) -> State:
        args = state["action"].get("args") or {}
        t0 = time.monotonic()
        try:
            out = box.read_document(**args)
        except (ToolError, TypeError) as e:
            out = {"error": str(e)}
        state["trace"].append({"type": "tool_call", "tool": "read_document", "args": args, "ok": "error" not in out,
                               "latency_ms": round((time.monotonic() - t0) * 1000)})
        return {**state, "messages": state["messages"] + [{"role": "user", "content": "TOOL RESULT " + json.dumps(out)}]}

    def route(state: State) -> str:
        if state["steps"] >= MAX_STEPS:
            return "stop"
        return "tool" if (state["action"] or {}).get("tool") == "read_document" else "stop"

    g = StateGraph(State)
    g.add_node("model", model)
    g.add_node("tool", tool)
    g.set_entry_point("model")
    g.add_conditional_edges("model", route, {"tool": "tool", "stop": END})
    g.add_edge("tool", "model")
    return g.compile()


def run(question: str = QUESTION, chat_fn: Callable = chat) -> dict:
    graph = build(chat_fn)
    start = time.monotonic()
    state = graph.invoke({"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}],
                          "steps": 0, "action": None, "trace": []}, {"recursion_limit": 2 * MAX_STEPS + 2})
    final = (state["action"] or {}).get("final")
    return {"final": final, "steps": state["steps"], "trace": state["trace"], "latency_ms": round((time.monotonic() - start) * 1000)}


if __name__ == "__main__":
    load_env()
    try:
        r = run(sys.argv[1] if len(sys.argv) > 1 else QUESTION)
    except LLMError as e:
        sys.exit(f"Model error: {e}")
    for t in r["trace"]:
        print(f"{t['type']:<10} {t.get('tool', '')} {json.dumps(t.get('args', ''))} {t['latency_ms']} ms")
    print(f"\nmodel calls: {r['steps']}  time: {r['latency_ms'] / 1000:.1f}s")
    print(json.dumps(r["final"], indent=2))
    ok = isinstance(r["final"], dict) and r["final"].get("minutes") == 6
    print("\nSPIKE CHECK:", "PASS (6 minutes, from sop-order-status.md)" if ok else "FAIL")
