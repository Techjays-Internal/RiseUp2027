"""The agent as an explicit LangGraph state machine (default engine).

Graph:  START -> model -> (tool calls? -> tools -> decided / stopped? -> END | model)
                       -> (prose answer -> nudge -> model)
Reuses tools.py (dispatcher + decision validation), the system prompt and the Trace format.

Harness in the graph (week 2): the model sees a context view kept under a budget (context.py);
repeated identical calls are answered from the earlier result, then stop the run (loop guard);
state is checkpointed after every step, so a run that failed can be resumed (`resume_agent`).

Thursday: a spend cap is checked before every model call (clean stop, `budget_exceeded`), and an
accepted APPROVE pauses at the `confirm` node until a person says yes or no (`confirm_agent`);
only a yes writes to the payment queue (payments.py). The model itself has no write tool.

Graph:  ... tools -> (APPROVE and payments on? -> confirm [pause] -> END)
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, TypedDict

import httpx
import openai
from langchain_core.messages import (AIMessage, AnyMessage, HumanMessage, RemoveMessage, SystemMessage,
                                     ToolMessage)
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Command, interrupt

from .. import context, faults, payments, tools
from ..config import Settings
from ..prompts import SYSTEM_PROMPT, user_message
from ..raw_loop import NUDGE, tool_faults, tool_kwargs
from ..resilience import call_with_retries
from ..trace import Trace, ms_since

LOOP_LIMIT = 3  # the 3rd identical call stops the run
_SETUP_LOCK = threading.Lock()


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    invoice: str
    model_calls: int
    decision: dict | None
    error: str | None
    stop: str | None                 # set by a guard that ends the run (e.g. loop_detected)
    calls_seen: dict[str, dict]      # "tool|canonical args" -> {"n", "step", "ok"}
    spent: dict                      # {"usd", "tokens", "last_usd", "last_tokens"} so far this run
    payment: dict | None             # outcome of the confirm step (queued / declined / refused)


def _key(name: str, args: dict) -> str:
    return f"{name}|{json.dumps(args, sort_keys=True)}"


def _over_budget(spent: dict, settings: Settings) -> str | None:
    """Stop before a call that would likely pass the cap: spent so far + the last call's size
    (the next prompt is at least as long). Dollars when priced, else tokens."""
    priced = settings.price_in_per_mtok is not None and settings.price_out_per_mtok is not None
    if priced and settings.run_max_cost_usd is not None:
        if spent["usd"] + spent["last_usd"] > settings.run_max_cost_usd:
            return (f"spent ~${spent['usd']:.4f} of the ${settings.run_max_cost_usd:.2f} run budget; "
                    f"the next model call (~${spent['last_usd']:.4f}) would go over")
    elif settings.run_max_tokens is not None:
        if spent["tokens"] + spent["last_tokens"] > settings.run_max_tokens:
            return (f"used {spent['tokens']} of the {settings.run_max_tokens} token run budget; "
                    f"the next model call (~{spent['last_tokens']}) would go over")
    return None


NO_SPEND = {"usd": 0.0, "tokens": 0, "last_usd": 0.0, "last_tokens": 0}


def payments_on(settings: Settings) -> bool:
    """The confirm step needs somewhere to write and saved state to pause and come back to."""
    return bool(settings.payment_db and settings.checkpoint_db)


def build_graph(settings: Settings, trace: Trace, invoice_path: str, checkpointer=None):
    llm = ChatOpenAI(
        model=settings.model, base_url=settings.base_url, api_key=settings.api_key,
        timeout=settings.timeout_s, max_retries=0, use_responses_api=False,
    ).bind_tools(tools.TOOL_SCHEMAS, tool_choice="auto")

    def call_model(state: State) -> dict:
        step = state["model_calls"] + 1
        spent = dict(state.get("spent") or NO_SPEND)
        over = _over_budget(spent, settings)
        if over:
            trace.add(step=step, type="guard", guard="budget", error=over, spent_usd=round(spent["usd"], 6),
                      spent_tokens=spent["tokens"], cap_usd=settings.run_max_cost_usd,
                      cap_tokens=settings.run_max_tokens)
            return {"stop": "budget_exceeded", "error": f"stopped: {over}"}
        view, report = context.fit(state["messages"], settings.context_budget_tokens, tools.TOOL_SCHEMAS,
                                   settings.context_keep_recent)
        if report:
            trace.add(step=step, type="context", **report)
        t0 = time.perf_counter()

        def invoke() -> AIMessage:
            if faults.model_down(settings.faults, step):  # injected: endpoint unreachable
                raise openai.APIConnectionError(request=httpx.Request("POST", settings.base_url))
            return llm.invoke(view)

        try:
            msg: AIMessage = call_with_retries(
                invoke, retries=settings.max_retries,
                base_s=settings.retry_base_s, on_retry=trace.retry_logger(step, "model"))
        except openai.APIError as e:
            trace.add(step=step, type="model_call", latency_ms=ms_since(t0), error=str(e))
            return {"model_calls": step, "error": f"model call failed: {e}"}
        usage = msg.usage_metadata or {}
        calls = [{"name": c["name"], "arguments": json.dumps(c["args"])} for c in msg.tool_calls]
        calls += [{"name": c.get("name"), "arguments": c.get("args"), "invalid": c.get("error")}
                  for c in msg.invalid_tool_calls]
        trace.add(step=step, type="model_call", latency_ms=ms_since(t0),
                  prompt_tokens=usage.get("input_tokens"), completion_tokens=usage.get("output_tokens"),
                  finish_reason=msg.response_metadata.get("finish_reason"),
                  served_model=msg.response_metadata.get("model_name"),
                  content=msg.content or None, tool_calls=calls)
        tokens = (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0)
        usd = trace.steps[-1].get("cost_usd") or 0.0
        spent = {"usd": spent["usd"] + usd, "tokens": spent["tokens"] + tokens, "last_usd": usd, "last_tokens": tokens}
        return {"messages": [msg], "model_calls": step, "spent": spent}

    def run_tools(state: State) -> dict:
        ai: AIMessage = state["messages"][-1]
        step = state["model_calls"]
        seen = {k: dict(v) for k, v in (state.get("calls_seen") or {}).items()}
        out: list[AnyMessage] = []

        def reply(call: dict, result: dict) -> None:
            out.append(ToolMessage(content=json.dumps(result), tool_call_id=call["id"]))

        for c in ai.tool_calls:
            t0 = time.perf_counter()
            raw, key = json.dumps(c["args"]), _key(c["name"], c["args"])
            prev = seen.get(key)
            # Loop guard: same tool, same arguments. A repeat of a failed lookup is a fair retry;
            # a repeat of one that worked, or of a refused decision, is a loop.
            if prev and (prev["ok"] or c["name"] == "submit_decision"):
                prev["n"] += 1
                if prev["n"] >= LOOP_LIMIT:
                    msg = (f"{c['name']} called {prev['n']} times with the same arguments "
                           f"(first at step {prev['step']})")
                    trace.add(step=step, type="guard", guard="loop", name=c["name"], arguments=raw, error=msg)
                    return {"messages": out, "calls_seen": seen, "stop": "loop_detected",
                            "error": f"stopped: {msg}"}
                if c["name"] != "submit_decision":
                    err = (f"repeated call: you already called {c['name']} with these arguments at step "
                           f"{prev['step']} and its result is above. Use it, or call submit_decision.")
                    trace.add(step=step, type="tool_call", name=c["name"], arguments=raw,
                              latency_ms=ms_since(t0), result=None, error=err, skipped=True)
                    reply(c, {"error": err})
                    continue
            if c["name"] == "submit_decision":
                decision, err = tools.validate_decision(raw, invoice_path, tool_faults(trace))
                if err and prev:
                    err += f" (this is the same decision that was refused at step {prev['step']})"
                trace.add(step=step, type="tool_call", name=c["name"], arguments=raw,
                          latency_ms=ms_since(t0), result=decision, error=err)
                if err is None:
                    return {"messages": out, "decision": decision, "calls_seen": seen}
                seen.setdefault(key, {"n": 1, "step": step, "ok": False})
                reply(c, {"error": f"decision rejected: {err}. Fix it and call submit_decision again."})
                continue
            result, err = tools.call_tool(c["name"], raw, **tool_kwargs(settings, trace, step, c["name"]))
            trace.add(step=step, type="tool_call", name=c["name"], arguments=raw,
                      latency_ms=ms_since(t0), result=result, error=err)
            seen[key] = {"n": prev["n"] + 1 if prev else 1, "step": prev["step"] if prev else step,
                         "ok": err is None}
            reply(c, result)
        for c in ai.invalid_tool_calls:  # unparseable arguments: tell the model
            reply(c, {"error": f"invalid arguments: {c.get('error')}"})
        return {"messages": out, "calls_seen": seen}

    def nudge(state: State) -> dict:
        """The model answered in text instead of calling a tool. The text reply is dropped from
        the conversation (it stays in the trace) before asking again: on Haiku most such replies
        claimed the tools were "not available", and kept in the history the claim repeated."""
        last = state["messages"][-1]
        drop = [RemoveMessage(id=last.id)] if isinstance(last, AIMessage) and last.id else []
        return {"messages": [*drop, HumanMessage(NUDGE)]}

    def confirm(state: State) -> dict:
        """Human in the loop before the write. Nothing here runs before interrupt(), so
        re-running the node on resume is safe; the write itself is idempotent."""
        prop = payments.proposal(state["decision"])
        problem = payments.vendor_payable(prop["vendor_id"])
        if problem:
            payment = {"status": "refused", "reason": problem, **prop}
            trace.add(step=state["model_calls"], type="payment", **payment)
            return {"payment": payment}
        answer = interrupt(prop)          # pauses the run here; resumed by confirm_agent
        if not answer.get("approved"):
            payment = {"status": "declined", "by": answer.get("by"), **prop}
        else:
            payment = payments.schedule_payment(settings.payment_db, prop, answer["run_id"], answer["by"])
        trace.add(step=state["model_calls"], type="payment", **payment)
        return {"payment": payment}

    def after_model(state: State) -> str:
        if state["error"] or state["model_calls"] >= settings.max_steps and not _has_calls(state):
            return END
        return "tools" if _has_calls(state) else "nudge"

    def after_tools(state: State) -> str:
        d = state["decision"]
        if d is not None and d["decision"] == "APPROVE" and payments_on(settings):
            return "confirm"
        if d is not None or state.get("stop") or state["model_calls"] >= settings.max_steps:
            return END
        return "model"

    g = StateGraph(State)
    g.add_node("model", call_model)
    g.add_node("tools", run_tools)
    g.add_node("nudge", nudge)
    g.add_node("confirm", confirm)
    g.add_edge(START, "model")
    g.add_conditional_edges("model", after_model, ["tools", "nudge", END])
    g.add_conditional_edges("tools", after_tools, ["model", "confirm", END])
    g.add_edge("nudge", "model")
    g.add_edge("confirm", END)
    return g.compile(checkpointer=checkpointer)


def _has_calls(state: State) -> bool:
    last = state["messages"][-1]
    return isinstance(last, AIMessage) and bool(last.tool_calls or last.invalid_tool_calls)


def _checkpointer(settings: Settings):
    """SQLite file (state survives the process) or in memory when CHECKPOINT_DB is empty."""
    if not settings.checkpoint_db:
        return InMemorySaver(), None
    path = Path(settings.checkpoint_db)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Eval workers share this file. SqliteSaver.setup() switches it to WAL, and that switch does not
    # wait for a lock: two workers starting together failed with "database is locked" (found
    # Thursday). So set up one at a time, and let later writes wait up to 30 s for the lock.
    conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
    saver = SqliteSaver(conn)
    with _SETUP_LOCK:
        saver.setup()
    return saver, conn


def _new_trace(invoice_path: str, settings: Settings, on_event, resumed_from: str | None = None) -> Trace:
    return Trace(engine="langgraph", model=settings.model, invoice=invoice_path, on_event=on_event,
                 price_in_per_mtok=settings.price_in_per_mtok,
                 price_out_per_mtok=settings.price_out_per_mtok,
                 faults=[f"{t}={m}" for t, m in settings.faults] or None, resumed_from=resumed_from)


def _finish(trace: Trace, final: dict, settings: Settings, thread_id: str) -> Trace:
    trace.thread_id = thread_id
    if final.get("__interrupt__"):
        return trace.finish("awaiting_confirmation", decision=final["decision"], payment={
            "status": "awaiting_confirmation", **final["__interrupt__"][0].value,
            "confirm_with": f"invoice-agent confirm {thread_id} --yes | --no"})
    if final["decision"] is not None:
        return trace.finish("completed", decision=final["decision"], payment=final.get("payment"))
    if final.get("stop"):
        return trace.finish(final["stop"], error=final["error"])
    if final["error"]:
        return trace.finish("error", error=final["error"] + (
            f" | resume with: invoice-agent resume {thread_id}" if settings.checkpoint_db else ""))
    return trace.finish("max_steps_exceeded",
                        error=f"no valid decision after {settings.max_steps} model calls")


def run_agent(invoice_path: str, settings: Settings,
              on_event: Callable[[dict], None] | None = None) -> Trace:
    trace = _new_trace(invoice_path, settings, on_event)
    saver, conn = _checkpointer(settings)
    try:
        graph = build_graph(settings, trace, invoice_path, saver)
        config = {"recursion_limit": settings.max_steps * 3 + 5,
                  "configurable": {"thread_id": trace.run_id}}
        final = graph.invoke(
            {"messages": [SystemMessage(SYSTEM_PROMPT), HumanMessage(user_message(invoice_path))],
             "invoice": invoice_path, "model_calls": 0, "decision": None, "error": None,
             "stop": None, "calls_seen": {}, "spent": dict(NO_SPEND), "payment": None},
            config)
        return _finish(trace, final, settings, trace.run_id)
    finally:
        if conn:
            conn.close()


def resume_agent(thread_id: str, settings: Settings,
                 on_event: Callable[[dict], None] | None = None) -> Trace:
    """Continue a run that stopped on an error (e.g. the model endpoint was down) from its last
    checkpoint: the messages, tool results and step count are restored, nothing is redone."""
    saver, conn = _checkpointer(settings)
    if conn is None:
        raise ValueError("resume needs CHECKPOINT_DB (state is only kept in memory)")
    try:
        config = {"recursion_limit": settings.max_steps * 3 + 5, "configurable": {"thread_id": thread_id}}
        probe = build_graph(settings, _new_trace("-", settings, None), "-", saver)
        values = probe.get_state(config).values
        if not values:
            raise ValueError(f"no saved state for run {thread_id}")
        if values.get("decision") is not None:
            raise ValueError(f"run {thread_id} already finished with a decision"
                             + (" and waits for confirmation: invoice-agent confirm" if probe.get_state(config).next
                                else ""))
        if values.get("stop"):
            raise ValueError(f"run {thread_id} was stopped by a guard ({values['stop']}); start a new run")
        trace = _new_trace(values["invoice"], settings, on_event, resumed_from=thread_id)
        graph = build_graph(settings, trace, values["invoice"], saver)
        # Clear the error and continue as if the last tool step had just finished -> model.
        graph.update_state(config, {"error": None}, as_node="tools")
        final = graph.invoke(None, config)
        return _finish(trace, final, settings, thread_id)
    finally:
        conn.close()


def confirm_agent(thread_id: str, settings: Settings, approved: bool, by: str,
                  on_event: Callable[[dict], None] | None = None) -> Trace:
    """Answer a run paused before the payment write: yes queues the payment, no leaves it."""
    if not payments_on(settings):
        raise ValueError("payments are off (set PAYMENT_DB and CHECKPOINT_DB)")
    saver, conn = _checkpointer(settings)
    try:
        config = {"recursion_limit": settings.max_steps * 3 + 5, "configurable": {"thread_id": thread_id}}
        probe = build_graph(settings, _new_trace("-", settings, None), "-", saver)
        snap = probe.get_state(config)
        if not snap.values:
            raise ValueError(f"no saved state for run {thread_id}")
        if "confirm" not in snap.next:
            done = snap.values.get("payment")
            raise ValueError(f"run {thread_id} is not waiting for confirmation"
                             + (f" (payment already {done['status']})" if done else ""))
        trace = _new_trace(snap.values["invoice"], settings, on_event, resumed_from=thread_id)
        graph = build_graph(settings, trace, snap.values["invoice"], saver)
        final = graph.invoke(Command(resume={"approved": approved, "by": by, "run_id": thread_id}), config)
        return _finish(trace, final, settings, thread_id)
    finally:
        if conn:
            conn.close()
