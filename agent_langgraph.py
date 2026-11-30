"""Personal Expense Tracker Agent - LangGraph version (Gemini).

Same tools, same system prompt and same evals as agent.py (the raw loop), but the loop is now a graph:

    START -> agent (Gemini) --tool calls?--> tools (ToolNode) -> agent ... -> END

Every run writes a step-by-step trace (model calls, tool calls, results, tokens, latency) via a callback.
"""
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from pydantic import BaseModel

import tools as t
from agent import SYSTEM  # same system prompt as the raw loop

load_dotenv()
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
RECURSION_LIMIT = 30  # max graph steps (agent + tools nodes) - stops runaway loops
TRACES = Path(__file__).parent / "traces"


# ---------- tools (thin wrappers over tools.py) ----------
class Row(BaseModel):
    date: str
    merchant: str
    amount: float
    category: str
    flag: bool
    reason: str = ""


@tool
def list_files() -> dict:
    """List available transaction CSV files."""
    return t.list_files()


@tool
def read_transactions(filename: str) -> dict:
    """Read all rows (date, merchant, amount) of one transaction file."""
    return t.read_transactions(filename)


@tool
def get_history(merchant: str) -> dict:
    """Get past (Oct-Nov) spending for a merchant: count, average, min, max. count=0 means new merchant."""
    return t.get_history(merchant)


@tool
def find_duplicates(filename: str) -> dict:
    """Find duplicate charges (same date, merchant, amount) in a transaction file."""
    return t.find_duplicates(filename)


@tool
def list_upcoming_bills(days: int = 7) -> dict:
    """List bills due within the next N days (default 7)."""
    return t.list_upcoming_bills(days)


@tool
def save_report(filename: str, rows: list[Row]) -> dict:
    """Save the categorized report: one row per transaction with category, flag and reason.
    filename is the transaction file name, e.g. dec_transactions.csv."""
    return t.save_report(filename, [r.model_dump() if hasattr(r, "model_dump") else dict(r) for r in rows])


TOOLS = [list_files, read_transactions, get_history, find_duplicates, list_upcoming_bills, save_report]


# ---------- trace callback ----------
class TraceHandler(BaseCallbackHandler):
    def __init__(self):
        self.steps, self.tin, self.tout = [], 0, 0
        self._llm_t0 = None
        self._tools = {}  # run_id -> (name, start time); parallel tool calls need separate entries

    def on_chat_model_start(self, serialized, messages, **kw):
        self._llm_t0 = time.time()

    def on_llm_end(self, response, **kw):
        latency = round(time.time() - (self._llm_t0 or time.time()), 2)
        msg = response.generations[0][0].message
        um = getattr(msg, "usage_metadata", None) or {}
        tin, tout = um.get("input_tokens", 0), um.get("output_tokens", 0)
        self.tin += tin
        self.tout += tout
        calls = [{"name": c["name"], "args": c["args"]} for c in (getattr(msg, "tool_calls", None) or [])]
        self.steps.append({"type": "model_call", "latency_s": latency, "tokens_in": tin,
                           "tokens_out": tout, "tool_calls": calls})
        print(f"[model] {latency}s in={tin} out={tout} calls={[c['name'] for c in calls]}")

    def on_tool_start(self, serialized, input_str, *, run_id=None, **kw):
        self._tools[run_id] = (kw.get("name") or serialized.get("name"), time.time())

    def on_tool_end(self, output, *, run_id=None, **kw):
        out = getattr(output, "content", output)
        name, t0 = self._tools.pop(run_id, (getattr(output, "name", None), time.time()))
        self.steps.append({"type": "tool_result", "name": name,
                           "latency_s": round(time.time() - t0, 3),
                           "result": str(out)[:2000]})
        print(f"   tool {name} -> {str(out)[:100]}")

    def on_tool_error(self, error, *, run_id=None, **kw):
        name, _ = self._tools.pop(run_id, (None, None))
        self.steps.append({"type": "tool_error", "name": name, "error": str(error)})
        print(f"   tool {name} ERROR {error}")


# ---------- graph ----------
def build_graph():
    llm = ChatGoogleGenerativeAI(model=MODEL, google_api_key=os.environ["GEMINI_API_KEY"], temperature=0)
    llm_with_tools = llm.bind_tools(TOOLS)

    def agent_node(state: MessagesState):
        return {"messages": [llm_with_tools.invoke([SystemMessage(content=SYSTEM)] + state["messages"])]}

    g = StateGraph(MessagesState)
    g.add_node("agent", agent_node)
    g.add_node("tools", ToolNode(TOOLS, handle_tool_errors=True))  # tool errors go back to the model
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition)  # tool call -> "tools", otherwise END
    g.add_edge("tools", "agent")
    return g.compile()


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)


def run(user_request: str) -> dict:
    graph = build_graph()
    handler = TraceHandler()
    try:
        result = graph.invoke({"messages": [HumanMessage(content=user_request)]},
                              config={"callbacks": [handler], "recursion_limit": RECURSION_LIMIT})
        final_text = _text(result["messages"][-1].content)
    except Exception as e:  # includes GraphRecursionError (max steps)
        final_text = f"STOPPED: {type(e).__name__}: {e}"

    TRACES.mkdir(exist_ok=True)
    tpath = TRACES / f"lg_run_{datetime.now():%Y%m%d_%H%M%S}.json"
    tpath.write_text(json.dumps({"request": user_request, "model": MODEL, "framework": "langgraph",
                                 "steps": handler.steps, "tokens_in": handler.tin,
                                 "tokens_out": handler.tout, "final": final_text}, indent=2, default=str),
                     encoding="utf-8")
    return {"final": final_text, "trace_file": tpath.name, "steps": len(handler.steps)}


if __name__ == "__main__":
    request = " ".join(sys.argv[1:]) or "Categorize dec_transactions.csv and flag anything unusual"
    out = run(request)
    print("\n=== RESULT ===\n" + out["final"])
    print(f"\n(trace: traces/{out['trace_file']})")
