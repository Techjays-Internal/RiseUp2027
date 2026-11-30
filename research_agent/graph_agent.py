"""STEP 7 - The research agent built with LangGraph.

Run:  uv run research "your research question"

The agent is a GRAPH. Nodes are steps; edges decide what runs next; a shared STATE
object flows through every node.

             ┌────────────────────────────────────────┐
             ▼                                        │
    START → agent ──(asked for tools)──→ tools ──(report not saved yet)
             │  │                          │
             │  └─(answered in plain text)→ nudge ──→ agent
             │                             │
             └─(refusal / max_tokens / step limit)    └─(report saved / step limit)──→ END
                           ▼
                          END

Compared with the raw loop (raw_loop.py):
- LangGraph runs the loop; we only write the nodes (agent, tools, nudge) and the routing rules.
- Per-run data (pages read, report path, step count) lives in the graph STATE, not in globals,
  so it is visible to every node and can later be checkpointed (saved/resumed) - week 2.
- Things that are NOT state (the API client, the tracer) are passed as RUNTIME CONTEXT.
"""

import json
import sys
import time
from dataclasses import dataclass
from typing import Annotated, Literal, TypedDict

from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.runtime import Runtime

from research_agent.config import settings
from research_agent.prompts import NUDGE, system_prompt
from research_agent.tools import TOOL_SCHEMAS, ToolContext, run_tool
from research_agent.tracing import Tracer

EFFORT = "medium"  # how hard Claude thinks per call: low / medium / high
MAX_NUDGES = 2     # how many times we remind Claude to use write_report before giving up


# ---------------------------------------------------------------------------------------
# 1. STATE - the data that flows through the graph. Each node returns a dict of updates.
# ---------------------------------------------------------------------------------------
class ResearchState(TypedDict):
    # add_messages is a "reducer": new messages are APPENDED instead of replacing the list
    messages: Annotated[list[AnyMessage], add_messages]
    step: int                 # model calls so far (our MAX_STEPS guard reads this)
    nudges: int               # reminders sent so far
    fetched_urls: list[str]   # pages read - write_report only accepts these as sources
    report_path: str | None   # set when write_report saves the report -> run is finished


# ---------------------------------------------------------------------------------------
# 2. RUNTIME CONTEXT - per-run objects that are not "data": the model client and tracer.
# ---------------------------------------------------------------------------------------
@dataclass
class RunContext:
    llm: object       # ChatAnthropic with our tools bound
    tracer: Tracer


def make_llm() -> ChatAnthropic:
    llm = ChatAnthropic(
        model=settings.model,
        max_tokens=16000,
        output_config={"effort": EFFORT},
        # If a safety filter wrongly declines, the API retries on a fallback model for us.
        betas=["server-side-fallback-2026-07-01"],
        model_kwargs={"fallbacks": "default"},
    )
    # bind_tools accepts our existing Anthropic-format schemas - no duplicate definitions.
    return llm.bind_tools(TOOL_SCHEMAS)


# ---------------------------------------------------------------------------------------
# 3. NODES - plain functions: (state, runtime) -> state updates
# ---------------------------------------------------------------------------------------
def agent_node(state: ResearchState, runtime: Runtime[RunContext]) -> dict:
    """Call Claude once with the system prompt + whole conversation (Claude is stateless)."""
    step = state["step"] + 1
    t0 = time.perf_counter()
    msg: AIMessage = runtime.context.llm.invoke([SystemMessage(system_prompt()), *state["messages"]])
    latency = time.perf_counter() - t0

    usage = msg.usage_metadata or {}
    stop_reason = msg.response_metadata.get("stop_reason")
    runtime.context.tracer.model_call(
        step, latency, _Usage(usage.get("input_tokens", 0), usage.get("output_tokens", 0)),
        stop_reason, msg.text, [{"id": c["id"], "name": c["name"], "input": c["args"]} for c in msg.tool_calls],
    )
    print(f"── Step {step} ── model call: {latency:.1f}s, tokens in/out "
          f"{usage.get('input_tokens')}/{usage.get('output_tokens')}, stop_reason={stop_reason}")
    if msg.text.strip():
        print(f"   Claude: {msg.text.strip()[:300]}")

    return {"messages": [msg], "step": step}


def tools_node(state: ResearchState, runtime: Runtime[RunContext]) -> dict:
    """Run every tool Claude asked for, using OUR run_tool (same code as the raw loop).

    We write this node ourselves instead of using LangGraph's prebuilt ToolNode so that:
    tools read/write the graph state, each call is traced in order, and the page budget
    and citation checks keep working exactly as before.
    """
    ai_msg: AIMessage = state["messages"][-1]
    # Rebuild the tools' per-run memory from the state...
    ctx = ToolContext(max_pages=settings.max_pages, min_domains=settings.min_domains, fetched_urls=set(state["fetched_urls"]),
                      report_path=state["report_path"])

    results = []
    for call in ai_msg.tool_calls:
        print(f"   → {call['name']}({_short_args(call['args'])})")
        t0 = time.perf_counter()
        result = run_tool(call["name"], call["args"], ctx)
        latency = time.perf_counter() - t0
        runtime.context.tracer.tool_call(state["step"], call["name"], call["args"], result, latency)
        print(f"     ← {_summarize(call['name'], result)}  ({latency:.1f}s)")
        results.append(ToolMessage(
            content=json.dumps(result, ensure_ascii=False),
            tool_call_id=call["id"],                         # links result to Claude's request
            status="error" if "error" in result else "success",
        ))

    # ...and write the tools' changes back into the state.
    return {"messages": results, "fetched_urls": sorted(ctx.fetched_urls), "report_path": ctx.report_path}


def nudge_node(state: ResearchState) -> dict:
    """Claude answered in plain text: remind it to submit via write_report."""
    print("   (No report submitted - asking Claude to use write_report.)")
    return {"messages": [HumanMessage(NUDGE)], "nudges": state["nudges"] + 1}


# ---------------------------------------------------------------------------------------
# 4. ROUTING - edges that decide what runs next (this is where guards live)
# ---------------------------------------------------------------------------------------
def route_after_agent(state: ResearchState) -> Literal["tools", "nudge", "__end__"]:
    msg: AIMessage = state["messages"][-1]
    if msg.response_metadata.get("stop_reason") in ("refusal", "max_tokens"):
        return END
    if msg.tool_calls:
        return "tools"
    if state["step"] >= settings.max_steps or state["nudges"] >= MAX_NUDGES:
        return END
    return "nudge"


def route_after_tools(state: ResearchState) -> Literal["agent", "__end__"]:
    if state["report_path"]:                    # write_report succeeded -> done
        return END
    if state["step"] >= settings.max_steps:     # guard: step limit
        return END
    return "agent"


# ---------------------------------------------------------------------------------------
# 5. BUILD THE GRAPH
# ---------------------------------------------------------------------------------------
def build_graph():
    graph = StateGraph(ResearchState, context_schema=RunContext)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_node("nudge", nudge_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_agent)
    graph.add_conditional_edges("tools", route_after_tools)
    graph.add_edge("nudge", "agent")
    return graph.compile()


def run_research(question: str) -> dict:
    """Run the agent once. Returns the run summary (same shape as the raw loop's)."""
    tracer = Tracer(question, settings.model, max_steps=settings.max_steps,
                    max_pages=settings.max_pages, effort=EFFORT, agent="langgraph")
    print(f"\nQUESTION: {question}\nMODEL: {settings.model} | max steps: {settings.max_steps} | "
          f"page budget: {settings.max_pages}\nTRACE: {tracer.path}\n")

    initial: ResearchState = {"messages": [HumanMessage(question)], "step": 0, "nudges": 0,
                              "fetched_urls": [], "report_path": None}
    final = initial
    stop = "error"
    try:
        # recursion_limit = max graph node runs; generous because our own step guard stops first.
        final = build_graph().invoke(initial, context=RunContext(llm=make_llm(), tracer=tracer),
                                     config={"recursion_limit": 4 * settings.max_steps + 10})
        stop = _stop_reason(final)
    except Exception as e:  # API errors etc. - still close the trace properly
        print(f"   Run failed: {type(e).__name__}: {e}")
        stop = f"error: {type(e).__name__}"

    summary = tracer.run_end(stop, final["report_path"], pages_read=len(final["fetched_urls"]))
    cost = f"${summary['cost_usd']:.4f}" if summary["cost_usd"] is not None else "n/a"
    print(f"\n{'=' * 70}")
    print(f"Stop: {stop} | steps: {summary['steps']} | tool calls: {summary['tool_calls']} "
          f"({summary['tool_errors']} errors) | pages read: {summary['pages_read']}")
    print(f"Tokens in/out: {summary['input_tokens']}/{summary['output_tokens']} | est. cost: {cost} "
          f"| time: {summary['total_latency_s']:.1f}s")
    print(f"Report: {final['report_path'] or 'none'}\nTrace:  {tracer.path}")
    return {**summary, "trace_path": str(tracer.path)}


# --- helpers ----------------------------------------------------------------------------
@dataclass
class _Usage:  # the tracer expects an object with these two attributes
    input_tokens: int
    output_tokens: int


def _stop_reason(state: ResearchState) -> str:
    if state["report_path"]:
        return "report_saved"
    last = state["messages"][-1]
    reason = getattr(last, "response_metadata", {}).get("stop_reason")
    if reason in ("refusal", "max_tokens"):
        return reason
    if state["nudges"] >= MAX_NUDGES:
        return "no_report_after_nudges"
    return "max_steps"


def _short_args(args: dict) -> str:
    parts = []
    for k, v in args.items():
        if k == "markdown":
            v = f"<{len(v)} chars>"
        elif k == "sources":
            v = f"<{len(v)} sources>"
        parts.append(f"{k}={v!r}")
    return ", ".join(parts)


def _summarize(tool: str, result: dict) -> str:
    if "error" in result:
        return f"ERROR: {result['error']}"
    if tool == "web_search":
        return f"{len(result['results'])} results"
    if tool == "fetch_page":
        return f"read '{result['title'][:60]}' ({len(result['text'])} chars, {result['pages_left']} pages left)"
    if tool == "write_report":
        return f"{result['status']}: {result.get('path') or result.get('problems')}"
    return str(result)[:100]
