r"""
langgraph_spike.py: framework spike #2 (time-boxed, throwaway-quality code).

RUNS IN WSL (Ubuntu), not Windows. LangGraph can't be installed on this laptop's
Windows Python (see DECISIONS.md #8). Setup steps are in the chat / write-up.

THE LANGGRAPH IDEA: the agent is a small FLOWCHART (a "graph")
    START -> [model] --(Claude asked for tools?)--> [tools] -> back to [model]
                     \--(no, final answer)------> END
    Each box is a "node" (a Python function); the arrows are "edges".
    For our single loop that's just two boxes, but the same style scales to
    branches, multiple agents, human approval steps, and saved checkpoints.

RUN (in Ubuntu, venv active, subAPI running in another Ubuntu tab)
    cd "/mnt/c/Users/Nikitha Gunasekaran/Documents/Rise_Up_2027/insightpilot"
    python spikes/langgraph_spike.py "What was net revenue by region last quarter?"
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))          # reuse our tools + prompt unchanged

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

import tools as T
from raw_loop import MAX_STEPS, SYSTEM_PROMPT

load_dotenv(ROOT / ".env")

llm = ChatOpenAI(model=os.getenv("LLM_MODEL", "claude"),
                 base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
                 api_key=os.getenv("LLM_API_KEY", "local-dev"),
                 max_retries=0, timeout=150)

# Same tools and descriptions as the other two versions, so the comparison is fair.
desc = {s["name"]: s["description"] for s in T.TOOL_SCHEMAS}
TOOLS = [StructuredTool.from_function(fn, name=fn.__name__, description=desc[fn.__name__])
         for fn in (T.list_tables, T.describe_table, T.get_metric_definitions, T.run_sql)]
llm_with_tools = llm.bind_tools(TOOLS)


def model_node(state: MessagesState):
    """Box 1: ask Claude what to do next (instructions + conversation so far)."""
    reply = llm_with_tools.invoke([SystemMessage(SYSTEM_PROMPT)] + state["messages"])
    return {"messages": [reply]}


graph = StateGraph(MessagesState)
graph.add_node("model", model_node)
graph.add_node("tools", ToolNode(TOOLS))                 # Box 2: runs whatever tools Claude asked for
graph.add_edge(START, "model")
graph.add_conditional_edges("model", tools_condition)    # tool calls? -> "tools", else -> END
graph.add_edge("tools", "model")
app = graph.compile()

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What was net revenue by region last quarter?"
    print("The agent as a graph (paste into mermaid.live to see the picture):")
    print(app.get_graph().draw_mermaid())

    t0 = time.perf_counter()
    # recursion_limit counts every box visited (model + tools), so ~2x our step limit.
    state = app.invoke({"messages": [HumanMessage(q)]}, {"recursion_limit": 2 * MAX_STEPS + 1})
    msgs = state["messages"]
    for m in msgs:
        if isinstance(m, AIMessage):
            for tc in m.tool_calls:
                print(f"  call   {tc['name']}({str(tc['args'])[:110]})")
        elif isinstance(m, ToolMessage):
            print(f"  return {m.name} -> {str(m.content)[:80]}")
    print("\n" + msgs[-1].content)
    ai = [m for m in msgs if isinstance(m, AIMessage)]
    tokens = sum((m.usage_metadata or {}).get("total_tokens", 0) for m in ai)
    print(f"\n--- {len(ai)} model calls, {sum(len(m.tool_calls) for m in ai)} tool calls, "
          f"{tokens} tokens, {time.perf_counter() - t0:.1f}s")
