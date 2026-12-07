"""Luna's main agent loop on LangGraph (docs/DESIGN.md §8, mode="graph").

Luna suggests, the geometry code checks: every fix goes through `luna.tools`, which verifies it with
`luna.geometry`. This module only decides who talks next and when to stop.

    START ──► model ◄──────────────────────────┐
                │                              │ not submitted, steps < max
                ├── tool calls ────────► tools ┤
                │                              └── submitted, or max_steps ──► END
                ├── no tool call (1st) ► nudge ──► model
                └── API error, no tool call after the nudge, or max_steps ──► END
    guards: budget cap (max_tokens/max_cost) before model ──► END · loop cap in tools ──► END

Why LangGraph rather than the hand-written loop in raw_agent.py:
- Explicit state: the messages, the step count and the stop flags live in one typed `State`, not in loop locals.
- Checkpointing: every step is saved by `InMemorySaver` under thread_id = run id, so a run can be inspected
  or resumed later.
- Human confirmation in Week 2: `interrupt()` inside a node pauses the graph (thanks to the checkpointer) until
  the coordinator answers, without rewriting the loop.
- Conditional edges: the stop rules (submitted, max_steps, nudge then no_submission, error) are small routing
  functions you can read on their own.

Week 2 harness (luna.harness): before each model call the run budget is checked (max_tokens / max_cost end the
run without another call), the messages sent to the model are trimmed (old tool results become one-line
summaries; the state keeps everything), the call is retried with capped exponential backoff, repeated identical
tool calls are nudged then stopped (loop_detected), and tool results go back as JSON marked as data.
"""
from __future__ import annotations

import json
import time
from typing import Annotated, TypedDict

import openai
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from . import harness, tools
from .config import SYSTEM_PROMPT, settings
from .trace import Tracer

NUDGE = (
    "Your last reply had no tool call. All four tools (list_clashes, inspect_clash, try_fix, submit_options) "
    "are available: call them through tool calls. If you have not verified a fix with try_fix yet, call try_fix now "
    "with your best candidate; otherwise call submit_options to finish."
)


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    steps: int  # model calls so far
    nudged: bool  # the model already got one "please submit" nudge
    error: str | None  # set by the model node when the API call fails
    stop: str | None  # set by a harness guard: max_tokens, max_cost or loop_detected


def make_llm():
    """ChatOpenAI pointed at subAPI (Chat Completions), with Luna's tools bound."""
    s = settings()
    llm = ChatOpenAI(model=s.model, base_url=s.base_url, api_key=s.api_key, max_retries=0, timeout=s.timeout_s)
    return llm.bind_tools(tools.TOOL_SCHEMAS)


def _invoke(llm, messages, retries: int = harness.DEFAULT_MODEL_RETRIES, sleep=None, tracer=None, step: int = 0):
    """Call the model with capped exponential backoff on 429/5xx/connection errors (luna.harness)."""
    def on_retry(attempt, ex, wait):
        if tracer is not None:
            harness.trace_event(tracer, "model_retry", step=step, attempt=attempt, status=harness.status_of(ex),
                                wait_s=round(wait, 2))
            tracer._say(f"      … {harness.status_of(ex)} from the model API, retry {attempt}/{retries} in {wait:.1f} s")
    return harness.call_with_retry(lambda: llm.invoke(messages), retries, sleep=sleep, on_retry=on_retry)


def _tool_calls(reply: AIMessage) -> list[dict]:
    """Well-formed and malformed tool calls. Malformed ones keep their raw string args; tools.call answers
    them with an error so the model can correct itself."""
    return [{"name": tc["name"] or "?", "args": tc["args"], "id": tc["id"] or ""}
            for tc in reply.tool_calls + reply.invalid_tool_calls]


def build_graph(session: tools.Session, tracer: Tracer, max_steps: int, llm=None,
                limits: harness.Limits | None = None, sleep=None):
    """The agent graph for one run. `session` (the scene and the submission) and the harness guards (budget, loop
    detector, trimmer) stay outside the saved state."""
    llm = llm or make_llm()
    limits = limits or harness.Limits.from_settings(max_steps)
    budget = harness.RunBudget(getattr(tracer, "model", None) or settings().model, max_steps,
                               limits.max_tokens, limits.max_cost_usd)
    loops = harness.LoopDetector(limits.max_repeats)
    trim = harness.ContextTrimmer(limits.keep_tool_results, harness.trim_langchain,
                                  lambda m: m.content if isinstance(m.content, str) else str(m.content), tracer)

    def model(state: State) -> dict:
        reason = budget.exceeded()
        if reason in (harness.MAX_TOKENS, harness.MAX_COST):  # max_steps is routed below, as before
            harness.announce_stop(tracer, reason, budget.message(reason), state["steps"])
            return {"stop": reason}
        step = state["steps"] + 1
        t0 = time.perf_counter()
        try:
            reply: AIMessage = _invoke(llm, trim(state["messages"], step), limits.model_retries, sleep, tracer, step)
        except openai.APIError as ex:
            return {"error": f"{type(ex).__name__}: {ex}"}
        usage = reply.usage_metadata or {}
        budget.add(usage.get("input_tokens"), usage.get("output_tokens"))
        calls = [tc["name"] for tc in _tool_calls(reply)]
        tracer.model_call(step, int((time.perf_counter() - t0) * 1000), usage.get("input_tokens"),
                          usage.get("output_tokens"), calls, reply.text)
        return {"messages": [reply], "steps": step}

    def run_tools(state: State) -> dict:
        results = []
        for tc in _tool_calls(state["messages"][-1]):
            t0 = time.perf_counter()
            check = loops.check(tc["name"], tc["args"])
            if check.action == "stop":
                message = loops.stop_message(tc["name"], check.count)
                harness.announce_stop(tracer, harness.LOOP_DETECTED, message, state["steps"])
                return {"messages": results, "stop": harness.LOOP_DETECTED}
            if check.action == "nudge":
                result = loops.nudge_result(tc["name"], check)
                harness.trace_event(tracer, "loop_nudge", step=state["steps"], name=tc["name"], count=check.count)
            else:
                result = tools.call(session, tc["name"], tc["args"])
                loops.record(tc["name"], tc["args"], result)
            tracer.tool_call(state["steps"], tc["name"], tc["args"], result, int((time.perf_counter() - t0) * 1000))
            results.append(ToolMessage(content=harness.wrap_tool_result(tc["name"], result), tool_call_id=tc["id"],
                                       name=tc["name"]))
        return {"messages": results}

    def nudge(state: State) -> dict:
        return {"messages": [HumanMessage(NUDGE)], "nudged": True}

    def after_model(state: State) -> str:
        if state["error"] or state.get("stop"):
            return END
        if _tool_calls(state["messages"][-1]):
            return "tools"
        if state["nudged"] or state["steps"] >= max_steps:
            return END
        return "nudge"

    def after_tools(state: State) -> str:
        if session.done or state.get("stop") or state["steps"] >= max_steps:
            return END
        return "model"

    graph = StateGraph(State)
    graph.add_node("model", model)
    graph.add_node("tools", run_tools)
    graph.add_node("nudge", nudge)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", after_model, ["tools", "nudge", END])
    graph.add_conditional_edges("tools", after_tools, ["model", END])
    graph.add_edge("nudge", "model")
    return graph.compile(checkpointer=InMemorySaver())


def stopped_reason(state: dict, session: tools.Session, max_steps: int) -> str:
    if state.get("error"):
        return "error"
    if session.done:
        return "submitted"
    if state.get("stop"):
        return state["stop"]
    if state.get("steps", 0) >= max_steps:
        return "max_steps"
    return "no_submission"


def run_graph(session: tools.Session, request: str, tracer: Tracer, max_steps: int,
              llm=None, limits: harness.Limits | None = None, sleep=None) -> tuple[str, int, str | None]:
    """Run the agent until it submits or a stop rule fires. Returns (stopped_reason, steps, error).

    `llm` is for tests: any object with `.invoke(messages) -> AIMessage`. By default it is ChatOpenAI on subAPI.
    `limits` overrides the harness caps from config; `sleep` replaces time.sleep in the retry backoff (tests).
    """
    graph = build_graph(session, tracer, max_steps, llm, limits, sleep)
    # Each model call is followed by at most one other node (tools or nudge), so 2 * max_steps graph steps are
    # enough. The limit is set well above that so our own max_steps rule is what stops a run.
    config = {"configurable": {"thread_id": tracer.run_id}, "recursion_limit": 3 * max_steps + 10}
    start = {"messages": [SystemMessage(SYSTEM_PROMPT), HumanMessage(request)], "steps": 0, "nudged": False,
             "error": None, "stop": None}
    try:
        state = graph.invoke(start, config)
    except Exception as ex:  # never crash the runner; the checkpoint still knows how far we got
        steps = graph.get_state(config).values.get("steps", 0)
        return "error", steps, f"{type(ex).__name__}: {ex}"
    reason = stopped_reason(state, session, max_steps)
    if reason == harness.MAX_STEPS:
        harness.announce_stop(tracer, reason, f"Stopped: step limit of {max_steps} reached after {state['steps']} "
                              "steps; no fix was applied.", state["steps"])
    return reason, state["steps"], state.get("error")
