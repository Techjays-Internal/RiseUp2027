"""The research agent built with LangGraph (week 1, step 7) + the week 2 harness guards.

Run:  uv run research "your research question"

The agent is a GRAPH. Nodes are steps; edges decide what runs next; a shared STATE
object flows through every node.

    START → agent ──(asked for tools)──→ tools ──(no guard fired)──→ agent
              │                            │
              │                            ├─(report saved)──→ END
              │                            └─(budget / loop guard)──→ wrap_up ──→ agent (last call,
              │                                                                 only write_report)
              ├─(plain text, under budget)→ nudge ──→ agent
              ├─(refusal)──→ END
              └─(wrap-up call gave no report, nudges used up, max_tokens)──→ finalize ──→ END

Where the guards sit (see guards.py):
- tools node, BEFORE a tool runs: argument validation (tools/validation.py), loop detection
  (same tool + same arguments is refused), circuit breaker (a tool that keeps failing is off).
- routing after tools: step cap, cost cap, repeated-call cap -> wrap_up.
- wrap_up: one last model call that can ONLY write the report, told to mark it partial.
- finalize: if there is still no report, our code saves the gathered pages itself.
- run_research: if the run crashes (e.g. the API is down after all retries), the last saved
  state is used to write the partial report - research is never thrown away.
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

from research_agent import guards
from research_agent.config import settings
from research_agent.prompts import NUDGE, system_prompt
from research_agent.tools import TOOL_SCHEMAS, ToolContext, run_tool
from research_agent.tools.report import SCHEMA as WRITE_REPORT_SCHEMA
from research_agent.tracing import Tracer, estimate_cost

EFFORT = "medium"  # how hard Claude thinks per call: low / medium / high
MAX_NUDGES = 2     # how many times we remind Claude to use write_report before giving up


# ---------------------------------------------------------------------------------------
# 1. STATE - the data that flows through the graph. Each node returns a dict of updates.
# ---------------------------------------------------------------------------------------
class ResearchState(TypedDict):
    # add_messages is a "reducer": new messages are APPENDED instead of replacing the list
    messages: Annotated[list[AnyMessage], add_messages]
    question: str
    step: int                 # model calls so far (step cap reads this)
    nudges: int               # reminders sent so far
    fetched_urls: list[str]   # pages read - write_report only accepts these as sources
    report_path: str | None   # set when a report is saved -> run is finished
    # --- week 2 harness state ---
    cost_usd: float           # estimated cost so far (cost cap reads this)
    last_call_cost: float     # cost of the latest model call = forecast for the next one
    context_tokens: int       # input tokens of the latest call = current context size
    seen_calls: dict[str, int]  # tool-call signature -> step it was first made (loop detection)
    repeats: int              # repeated calls refused so far
    fail_streak: dict[str, int]  # consecutive infrastructure failures per tool (circuit breaker)
    warned: bool              # budget warning already sent
    stop: str | None          # set when a guard ends the run early (max_steps, max_cost, ...)


# ---------------------------------------------------------------------------------------
# 2. RUNTIME CONTEXT - per-run objects that are not "data": the model clients and tracer.
# ---------------------------------------------------------------------------------------
@dataclass
class RunContext:
    llm: object        # ChatAnthropic with all tools bound
    llm_final: object  # same model with ONLY write_report bound (used for the wrap-up call)
    tracer: Tracer
    confirm: object = None  # asked before a report is saved (None = approve automatically)


def make_llm(tools: list[dict] = TOOL_SCHEMAS) -> ChatAnthropic:
    llm = ChatAnthropic(
        model=settings.model,
        max_tokens=16000,
        output_config={"effort": EFFORT},
        # Harness: the SDK retries 429 / 5xx / connection errors with exponential backoff,
        # and the timeout stops one hung call from freezing the run.
        max_retries=settings.api_max_retries,
        default_request_timeout=settings.api_timeout_s,
        # If a safety filter wrongly declines, the API retries on a fallback model for us.
        betas=["server-side-fallback-2026-07-01"],
        # Prompt caching (week 2): every call re-sends the whole conversation, so mark the
        # request for automatic caching - the unchanged prefix is then read from the cache at
        # 5% of the input price instead of being paid in full again on every step.
        model_kwargs={"fallbacks": "default", "cache_control": {"type": "ephemeral"}},
    )
    # bind_tools accepts our existing Anthropic-format schemas - no duplicate definitions.
    return llm.bind_tools(tools)


# ---------------------------------------------------------------------------------------
# 3. NODES - plain functions: (state, runtime) -> state updates
# ---------------------------------------------------------------------------------------
def agent_node(state: ResearchState, runtime: Runtime[RunContext]) -> dict:
    """Call Claude once with the system prompt + whole conversation (Claude is stateless)."""
    step = state["step"] + 1
    llm = runtime.context.llm_final if state["stop"] else runtime.context.llm
    t0 = time.perf_counter()
    msg: AIMessage = llm.invoke([SystemMessage(system_prompt()), *state["messages"]])
    latency = time.perf_counter() - t0

    usage = msg.usage_metadata or {}
    raw = msg.response_metadata.get("usage") or {}  # the API's own numbers (cache split included)
    tokens_in, tokens_out = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    cache_read = raw.get("cache_read_input_tokens") or 0
    cache_write = raw.get("cache_creation_input_tokens") or 0
    stop_reason = msg.response_metadata.get("stop_reason")
    runtime.context.tracer.model_call(
        step, latency, _Usage(tokens_in, tokens_out, cache_read, cache_write),
        stop_reason, msg.text, [{"id": c["id"], "name": c["name"], "input": c["args"]} for c in msg.tool_calls],
    )
    call_cost = estimate_cost(settings.model, tokens_in, tokens_out, cache_read, cache_write) or 0.0
    cost = state["cost_usd"] + call_cost
    print(f"── Step {step} ── model call: {latency:.1f}s, tokens in/out {tokens_in}/{tokens_out} "
          f"(cached {cache_read}), "
          f"stop_reason={stop_reason}, cost so far ${cost:.3f}")
    if msg.text.strip():
        print(f"   Claude: {msg.text.strip()[:300]}")

    return {"messages": [msg], "step": step, "cost_usd": cost, "last_call_cost": call_cost,
            "context_tokens": tokens_in + tokens_out}


def tools_node(state: ResearchState, runtime: Runtime[RunContext]) -> dict:
    """Run every tool Claude asked for - after the harness guards have had their say."""
    ai_msg: AIMessage = state["messages"][-1]
    tracer = runtime.context.tracer
    # Rebuild the tools' per-run memory from the state...
    ctx = ToolContext(max_pages=settings.max_pages, min_domains=settings.min_domains,
                      fetched_urls=set(state["fetched_urls"]), report_path=state["report_path"],
                      wrapping_up=bool(state["stop"]), confirm=runtime.context.confirm)
    seen, repeats, streak = dict(state["seen_calls"]), state["repeats"], dict(state["fail_streak"])

    results = []
    for call in ai_msg.tool_calls:
        name, args = call["name"], call["args"]
        print(f"   → {name}({_short_args(args)})")
        sig = guards.call_signature(name, args) if isinstance(args, dict) else f"{name}:{args!r}"
        t0 = time.perf_counter()

        if sig in seen:                                   # guard: loop detection
            result = guards.repeated_call_error(name, seen[sig])
            repeats += 1
            tracer.guard(state["step"], "repeated_call", f"{name} {json.dumps(args)[:200]}")
        elif guards.breaker_open(streak, name):           # guard: circuit breaker
            result = guards.tool_down_error(name)
            tracer.guard(state["step"], "tool_unavailable", name)
        else:
            result = run_tool(name, args, ctx)
            seen[sig] = state["step"]
            streak = guards.update_fail_streak(streak, name, result)
            if guards.breaker_open(streak, name) and streak[name] == guards.BREAKER_LIMIT:
                tracer.guard(state["step"], "breaker_tripped", f"{name} switched off after "
                             f"{guards.BREAKER_LIMIT} failures in a row")
                result = {**result, "hint": guards.tool_down_error(name)["hint"]}

        latency = time.perf_counter() - t0
        tracer.tool_call(state["step"], name, args, result, latency)
        print(f"     ← {_summarize(name, result)}  ({latency:.1f}s)")
        results.append(result)

    # Guard: soft budget warning, sent once, attached to the last tool result.
    warned = state["warned"]
    warning = None if warned or state["stop"] else guards.budget_warning(
        state["step"], state["cost_usd"], max_steps=settings.max_steps, max_cost=settings.max_cost_usd)
    if warning and results and not ctx.report_path:
        results[-1] = {**results[-1], "budget_warning": warning}
        warned = True
        tracer.guard(state["step"], "budget_warning", warning)
        print(f"   ! {warning}")

    messages = [
        ToolMessage(content=json.dumps(r, ensure_ascii=False), tool_call_id=call["id"],  # links result to request
                    status="error" if "error" in r else "success")
        for call, r in zip(ai_msg.tool_calls, results)
    ]
    update = {"messages": messages, "fetched_urls": sorted(ctx.fetched_urls), "report_path": ctx.report_path,
              "seen_calls": seen, "repeats": repeats, "fail_streak": streak, "warned": warned}
    if ctx.declined:
        tracer.guard(state["step"], "user_declined", "user said no to saving the report")
        update["stop"] = "user_declined"
    # ...and write the tools' changes back into the state.
    return update


def nudge_node(state: ResearchState) -> dict:
    """Claude answered in plain text: remind it to submit via write_report."""
    print("   (No report submitted - asking Claude to use write_report.)")
    return {"messages": [HumanMessage(NUDGE)], "nudges": state["nudges"] + 1}


def wrap_up_node(state: ResearchState, runtime: Runtime[RunContext]) -> dict:
    """A cap was hit: give Claude one last call, with only write_report available."""
    reason = _guard_reason(state)
    runtime.context.tracer.guard(state["step"], "stop", reason)
    print(f"\n!! Guard: {guards.STOP_EXPLANATIONS.get(reason, reason)} - asking for a partial report.")
    return {"messages": [HumanMessage(guards.wrap_up_message(reason))], "stop": reason}


def finalize_node(state: ResearchState, runtime: Runtime[RunContext]) -> dict:
    """Still no report: our code saves what was gathered, so the research is not lost."""
    reason = state["stop"] or _stop_reason(state)
    path = _save_partial(state, reason)
    runtime.context.tracer.guard(state["step"], "partial_report_by_code", path)
    print(f"!! Saved the gathered pages as a partial report: {path}")
    return {"report_path": path, "stop": reason}


# ---------------------------------------------------------------------------------------
# 4. ROUTING - edges that decide what runs next (this is where the stop guards live)
# ---------------------------------------------------------------------------------------
def _guard_reason(state: ResearchState) -> str | None:
    return guards.budget_exceeded(state["step"], state["cost_usd"], state["repeats"],
                                  max_steps=settings.max_steps, max_cost=settings.max_cost_usd,
                                  max_repeats=settings.max_repeats, next_call_cost=state["last_call_cost"],
                                  context_tokens=state["context_tokens"],
                                  max_context_tokens=settings.max_context_tokens)


def route_after_agent(state: ResearchState) -> Literal["tools", "nudge", "wrap_up", "finalize", "__end__"]:
    msg: AIMessage = state["messages"][-1]
    if msg.response_metadata.get("stop_reason") == "refusal":
        return END
    if msg.tool_calls:
        return "tools"
    if state["stop"] or state["nudges"] >= MAX_NUDGES or msg.response_metadata.get("stop_reason") == "max_tokens":
        return "finalize"                   # the last chance was used, or the reply was cut off
    if _guard_reason(state):
        return "wrap_up"
    return "nudge"


def route_after_tools(state: ResearchState) -> Literal["agent", "wrap_up", "finalize", "__end__"]:
    if state["report_path"] or state["stop"] == "user_declined":  # saved, or the user said no -> done
        return END
    if state["stop"]:                       # the wrap-up call's report was rejected
        return "finalize"
    if _guard_reason(state):                # guard: steps / cost / repeated calls
        return "wrap_up"
    return "agent"


# ---------------------------------------------------------------------------------------
# 5. BUILD THE GRAPH
# ---------------------------------------------------------------------------------------
def build_graph():
    graph = StateGraph(ResearchState, context_schema=RunContext)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tools_node)
    graph.add_node("nudge", nudge_node)
    graph.add_node("wrap_up", wrap_up_node)
    graph.add_node("finalize", finalize_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route_after_agent)
    graph.add_conditional_edges("tools", route_after_tools)
    graph.add_edge("nudge", "agent")
    graph.add_edge("wrap_up", "agent")
    graph.add_edge("finalize", END)
    return graph.compile()


def initial_state(question: str) -> ResearchState:
    return {"messages": [HumanMessage(question)], "question": question, "step": 0, "nudges": 0,
            "fetched_urls": [], "report_path": None, "cost_usd": 0.0, "last_call_cost": 0.0, "context_tokens": 0, "seen_calls": {}, "repeats": 0,
            "fail_streak": {}, "warned": False, "stop": None}


def run_research(question: str, run_context: RunContext | None = None, confirm=None) -> dict:
    """Run the agent once. Returns the run summary (same shape as the raw loop's, plus
    `partial`: True when the report was written after a guard stopped the run)."""
    tracer = run_context.tracer if run_context else Tracer(
        question, settings.model, max_steps=settings.max_steps, max_pages=settings.max_pages,
        max_cost_usd=settings.max_cost_usd, effort=EFFORT, agent="langgraph")
    print(f"\nQUESTION: {question}\nMODEL: {settings.model} | max steps: {settings.max_steps} | "
          f"page budget: {settings.max_pages} | cost cap: ${settings.max_cost_usd:.2f}\nTRACE: {tracer.path}\n")

    ctx = run_context or RunContext(llm=make_llm(), llm_final=make_llm([WRITE_REPORT_SCHEMA]), tracer=tracer,
                                    confirm=confirm)
    final = initial_state(question)
    try:
        # stream_mode="values" yields the full state after every node, so if the run crashes
        # we still have the latest state and can save what was gathered.
        # recursion_limit = max graph node runs; generous because our own step guard stops first.
        for final in build_graph().stream(final, context=ctx, stream_mode="values",
                                          config={"recursion_limit": 4 * settings.max_steps + 20}):
            pass
        stop = final["stop"] or _stop_reason(final)
    except Exception as e:  # API down after all retries, etc.
        print(f"   Run failed: {type(e).__name__}: {str(e)[:300]}")
        stop = f"error: {type(e).__name__}"
        if not final["report_path"]:
            final = {**final, "report_path": _save_partial(final, stop)}
            tracer.guard(final["step"], "partial_report_by_code", final["report_path"])
            print(f"!! Saved the gathered pages as a partial report: {final['report_path']}")

    partial = stop != "report_saved" and bool(final["report_path"])
    summary = tracer.run_end(stop, final["report_path"], pages_read=len(final["fetched_urls"]), partial=partial)
    cost = f"${summary['cost_usd']:.4f}" if summary["cost_usd"] is not None else "n/a"
    print(f"\n{'=' * 70}")
    print(f"Stop: {stop}{' (partial report)' if partial else ''} | steps: {summary['steps']} | "
          f"tool calls: {summary['tool_calls']} ({summary['tool_errors']} errors) | pages read: {summary['pages_read']}")
    print(f"Tokens in/out: {summary['input_tokens']}/{summary['output_tokens']} "
          f"(cache read {summary['cache_read_tokens']}, written {summary['cache_write_tokens']}) | est. cost: {cost} "
          f"| time: {summary['total_latency_s']:.1f}s")
    print(f"Report: {final['report_path'] or 'none'}\nTrace:  {tracer.path}")
    return {**summary, "trace_path": str(tracer.path)}


# --- helpers ----------------------------------------------------------------------------
@dataclass
class _Usage:  # the tracer expects an object with these attributes
    input_tokens: int
    output_tokens: int
    cache_read_input_tokens: int = 0
    cache_creation_input_tokens: int = 0


def _stop_reason(state: ResearchState) -> str:
    if state["stop"]:
        return state["stop"]
    last = state["messages"][-1]
    if state["report_path"]:
        return "report_saved"
    reason = getattr(last, "response_metadata", {}).get("stop_reason")
    if reason in ("refusal", "max_tokens"):
        return reason
    if state["nudges"] >= MAX_NUDGES:
        return "no_report_after_nudges"
    return "max_steps"


def _save_partial(state: ResearchState, reason: str) -> str:
    """Collect the pages read (title + url) and the agent's last words, and save them."""
    pages, notes = {}, ""
    for m in state["messages"]:
        if isinstance(m, ToolMessage):
            try:
                r = json.loads(m.content)
            except (TypeError, ValueError):
                continue
            if isinstance(r, dict) and r.get("text") and r.get("url"):
                pages[r["url"]] = {"url": r["url"], "title": r.get("title", "")}
        elif isinstance(m, AIMessage) and m.text.strip():
            notes = m.text
    return guards.write_partial_report(state["question"], reason, list(pages.values()), notes)


def _short_args(args) -> str:
    if not isinstance(args, dict):
        return repr(args)[:80]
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
        return f"ERROR [{result.get('error_type', '?')}]: {result['error']}"
    if tool == "web_search":
        return f"{len(result['results'])} results"
    if tool == "fetch_page":
        return f"read '{result['title'][:60]}' ({len(result['text'])} chars, {result['pages_left']} pages left)"
    if tool == "write_report":
        return f"{result['status']}: {result.get('path') or result.get('problems')}"
    return str(result)[:100]
