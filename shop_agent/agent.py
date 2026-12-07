"""
The LangGraph agent.

create_agent() builds a small graph with two nodes that loop:

    model  --(asked for tools?)-->  tools  -->  model  --> ... --> final answer

The model node calls the LLM. If the reply contains tool calls, the tools node
runs them and feeds the results back. The loop ends when the model replies
with plain text, or when the step limit is reached.

Human approval (approval=True)
------------------------------
The two draft tools then stop and ask the manager before anything is saved:

    model asks for create_po_draft
      -> the tool checks the order and works out the totals
      -> interrupt(): LangGraph saves the whole run and stops
      -> one extra model call writes the findings so far, so the manager
         reads the full picture before deciding
      -> run_agent() returns status "waiting_approval" with the findings
         and the proposals
    ... the manager clicks Approve or Reject ...
      -> resume_agent() continues the saved run with the decisions
      -> the tool saves the file as approved or rejected
      -> the model sees the result and carries on

Two LangGraph features make this work: interrupt(), which pauses, and a
checkpointer, which keeps the paused run so it can be continued later.

Paused runs are kept on disk, in data/agent_runs.db (SQLite): the
checkpointer stores the conversation there, and a small table next to it
stores what this file needs to carry on (the trace so far, the proposals).
So a run that is waiting for the manager survives a restart of the program.

The harness guards (Week 2)
---------------------------
create_agent() also takes middleware: code that runs before every model call
and around every tool call. Ours is HarnessGuard (harness.py). It stops a run
that costs too much or repeats itself, refuses bad tool inputs, shortens old
tool results when the conversation gets long, and flags tool output that
reads like an instruction. A run stopped by a guard ends with status
"budget" or "loop" and a plain message, like the step limit does.
"""

import functools
import json
import os
import re
import sqlite3
import threading

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command, interrupt

from shop_agent import tools as shop_tools
from shop_agent.harness import GuardState, HarnessGuard, RunStopped
from shop_agent.prompts import build_system_prompt
from shop_agent.tools import ALL_TOOLS
from shop_agent.tracing import TraceCallbackHandler, TraceWriter

load_dotenv()  # reads .env into environment variables

DEFAULT_MAX_STEPS = 25  # graph steps: one model call or one round of tools each

# Wrap the plain functions. LangChain builds each tool's JSON schema from the
# function's type hints and uses the docstring as the description.
TOOLS = [tool(func) for func in ALL_TOOLS]


def ask_manager_first(create, build):
    """Make the approval version of a draft tool.

    `create` is the normal tool (create_po_draft); the model sees the same
    name, description and arguments. `build` is the function that checks the
    request and returns the draft without saving it.
    """
    @functools.wraps(create)  # copy the name, docstring and type hints
    def tool_with_approval(**kwargs):
        draft = build(**kwargs)
        if "error" in draft:
            return draft  # a bad request goes straight back to the model
        # interrupt() pauses the graph here and hands `draft` to whoever
        # called the agent. When the run is resumed, LangGraph runs this
        # function again from the top, and this time interrupt() returns the
        # manager's decision: {"action": "approve" or "reject", "note": "..."}.
        decision = interrupt(draft)
        return shop_tools.save_draft(draft, decision["action"], decision.get("note", ""))
    return tool_with_approval


# Same tools, except that the two draft tools ask the manager first.
_WITH_APPROVAL = {
    "create_po_draft": ask_manager_first(shop_tools.create_po_draft, shop_tools.build_po_draft),
    "create_promo_draft": ask_manager_first(shop_tools.create_promo_draft, shop_tools.build_promo_draft),
}
APPROVAL_TOOLS = [tool(_WITH_APPROVAL.get(func.__name__, func)) for func in ALL_TOOLS]

# Sent once if the model returns an empty reply (it happens now and then
# through the gateway), so one bad reply does not end the run with no answer.
EMPTY_REPLY_NUDGE = ("Your last reply was empty. Continue from where you were: call the "
                     "tool you need next, or write your final answer for the manager.")

# Seen a few times in every 30 runs: the gateway's model tries to call the
# tools in its own way, is told "No such tool available", and gives up
# without one tool request reaching this program. Its wording varies ("the
# stock tool wasn't available", "the tools returned errors saying they are
# not available"), so the test is: NO tool has run, and the answer blames the
# tools. The run is then asked once more.
NO_TOOL_GLITCH = re.compile(
    r"no such tool"
    r"|tools?\b[^.\n]{0,80}\b(not available|unavailable|(wasn|weren|isn|aren)['’]?t available"
    r"|returned (an? )?(\S+ )?errors?|(are|is|were|was) (down|missing))",
    re.IGNORECASE)
NO_TOOL_NUDGE = ("Your tools ARE available: get_stock, get_sales, get_expiring_batches, "
                 "forecast_demand, get_suppliers, get_open_orders, create_po_draft, create_promo_draft and "
                 "query_db. Request them in the normal tool-call format and answer the "
                 "manager's question.")

FINDINGS_REQUEST = """You are about to ask the manager to approve the proposals listed below. Nothing
has been saved or approved yet.

Before they decide, write your findings for the manager, from the tool results
above: what needs action and why, with the numbers, and what you checked that
needs no action. Do not call any tool. Do not say that a draft, order or promo
has been created, saved or approved. Do not ask the manager a question: the
approve and reject buttons are shown right below your text.

Proposals waiting for a decision:
{proposals}"""

# Paused runs are stored in this SQLite file, separate from the shop's data.
RUNS_DB = shop_tools.ROOT / "data" / "agent_runs.db"
_WAITING = {}  # run_id -> the run's writer, settings and pending proposals
_store = {"path": None, "conn": None, "checkpointer": None}
_store_lock = threading.Lock()


def _runs_db() -> sqlite3.Connection:
    """The connection to RUNS_DB, opened on first use. One connection is
    shared: the agent runs on worker threads, so every use takes the lock."""
    if _store["path"] != RUNS_DB:
        if _store["conn"] is not None:
            _store["conn"].close()
        RUNS_DB.parent.mkdir(exist_ok=True)
        conn = sqlite3.connect(RUNS_DB, check_same_thread=False, timeout=10)
        conn.execute("CREATE TABLE IF NOT EXISTS waiting_runs "
                     "(run_id TEXT PRIMARY KEY, saved_at TEXT, record TEXT)")
        conn.commit()
        _store.update(path=RUNS_DB, conn=conn, checkpointer=SqliteSaver(conn))
    return _store["conn"]


def _checkpointer() -> SqliteSaver:
    """LangGraph's checkpointer: it saves the whole conversation of a paused
    run under its run id, on disk."""
    with _store_lock:
        _runs_db()
        return _store["checkpointer"]


def _save_waiting(run: dict) -> None:
    """Remember a paused run on disk, so resume_agent() can find it later."""
    writer, guard = run["writer"], run["guard"]
    record = {"writer": writer.snapshot(), "max_steps": run["max_steps"],
              "approval": run["approval"], "pending": run["pending"],
              "findings": run["findings"], "question": run.get("question", ""),
              "max_cost_usd": guard.max_cost_usd, "context_max_chars": guard.context_max_chars}
    with _store_lock:
        conn = _runs_db()
        conn.execute("INSERT OR REPLACE INTO waiting_runs VALUES (?, datetime('now'), ?)",
                     (writer.run_id, json.dumps(record, default=str)))
        conn.commit()


def _load_waiting(run_id: str) -> dict | None:
    """Rebuild a paused run from disk (after a restart)."""
    with _store_lock:
        row = _runs_db().execute("SELECT record FROM waiting_runs WHERE run_id = ?",
                                 (run_id,)).fetchone()
    if row is None:
        return None
    record = json.loads(row[0])
    return {"writer": TraceWriter.restore(record["writer"]), "max_steps": record["max_steps"],
            "approval": record["approval"], "pending": record["pending"],
            "findings": record["findings"], "question": record["question"],
            # The loop guard starts fresh after a restart; the limits are kept.
            "guard": GuardState(max_cost_usd=record["max_cost_usd"],
                                context_max_chars=record["context_max_chars"])}


def _forget_waiting(run_id: str, finished: bool = False) -> None:
    with _store_lock:
        conn = _runs_db()
        conn.execute("DELETE FROM waiting_runs WHERE run_id = ?", (run_id,))
        conn.commit()
        checkpointer = _store["checkpointer"]
    if finished:
        checkpointer.delete_thread(run_id)  # the saved conversation is no longer needed


def list_waiting() -> list[dict]:
    """Runs that are waiting for the manager's decision, oldest first:
    run_id, question, saved_at, findings and the pending proposals."""
    with _store_lock:
        rows = _runs_db().execute(
            "SELECT run_id, saved_at, record FROM waiting_runs ORDER BY saved_at").fetchall()
    waiting = []
    for run_id, saved_at, text in rows:
        record = json.loads(text)
        waiting.append({"run_id": run_id, "saved_at": saved_at, "question": record["question"],
                        "findings": record["findings"], "pending": record["pending"]})
    return waiting


def make_model():
    """The chat model named in .env. (The harness tests replace this function
    with one that returns a scripted fake model.)"""
    model_name = os.getenv("MODEL")
    if not model_name:
        raise RuntimeError("MODEL is not set. Copy .env.example to .env first.")
    # init_chat_model picks the provider from the "provider:model" prefix.
    # The API key and base URL come from the environment (OPENAI_API_KEY,
    # OPENAI_BASE_URL). No temperature/max_tokens: SubAPI rejects them.
    # timeout: give up on one model call after 180 seconds. max_retries: the
    # client then tries again, up to 2 more times, waiting longer each time
    # (exponential backoff), on timeouts, connection errors and 429/5xx.
    return init_chat_model(model_name, timeout=180, max_retries=2)


def build_agent(approval: bool = False, guards: list | None = None):
    model = make_model()
    middleware = guards or []
    if approval:
        return create_agent(model, tools=APPROVAL_TOOLS, system_prompt=build_system_prompt(),
                            middleware=middleware, checkpointer=_checkpointer())
    return create_agent(model, tools=TOOLS, system_prompt=build_system_prompt(),
                        middleware=middleware)


def run_agent(question: str, verbose: bool = False, max_steps: int | None = None,
              on_event=None, approval: bool = False, max_cost: float | None = None) -> dict:
    """Run one question through the agent. Never raises; returns a summary dict:
    answer, status, drafts, trace_path, steps, tool_calls, tokens, cost_usd,
    guards, latency_ms.

    status is "ok", or how the run was cut short: "step_limit", "budget"
    (max_cost, default MAX_COST_USD from .env), "loop" or "error".

    With approval=True the result can have status "waiting_approval". Then
    `pending` lists the proposals, each {"id", "draft"}; pass the manager's
    decisions to resume_agent() to continue.
    """
    max_steps = max_steps or int(os.getenv("MAX_STEPS", DEFAULT_MAX_STEPS))
    # on_event: optional function that receives each trace event as it happens.
    writer = TraceWriter(question, os.getenv("MODEL", "unknown"), verbose=verbose,
                         on_event=on_event)
    run = {"writer": writer, "max_steps": max_steps, "approval": approval, "pending": [],
           "findings": "", "question": question, "guard": GuardState(max_cost_usd=max_cost)}
    return _advance(run, {"messages": [{"role": "user", "content": question}]})


def resume_agent(run_id: str, decisions: dict, on_event=None) -> dict:
    """Continue a run that is waiting for approval.

    decisions maps each pending proposal's id to
    {"action": "approve" or "reject", "note": "optional text for the agent"}.
    Returns the same kind of dict as run_agent (and may be waiting again, if
    the agent made a revised proposal after a rejection).
    """
    # In memory if the program has been running since the pause; otherwise
    # rebuilt from disk.
    run = _WAITING.pop(run_id, None) or _load_waiting(run_id)
    if run is None:
        return {"answer": "This run is no longer waiting for a decision (it was already "
                          "answered, or its record is gone). Please ask again.",
                "status": "error", "run_id": run_id, "pending": [], "findings": "", "drafts": [],
                "trace_path": "", "steps": 0, "model_calls": 0, "tool_calls": 0,
                "tools_used": [], "tokens": 0, "cost_usd": 0.0, "guards": [], "latency_ms": 0}
    _forget_waiting(run_id)  # it is being answered now
    writer = run["writer"]
    writer.on_event = on_event
    writer.resume_clock()
    answers = {}
    for proposal in run["pending"]:
        decision = decisions.get(proposal["id"]) or {"action": "reject", "note": "No decision given."}
        answers[proposal["id"]] = decision
        writer.approval(describe_draft(proposal["draft"]), decision["action"], decision.get("note", ""))
    # Command(resume=...) tells LangGraph to continue the saved run and what
    # each waiting interrupt() call should return.
    return _advance(run, Command(resume=answers))


def describe_draft(draft: dict) -> str:
    """One short line naming a proposal, for the trace and the screen."""
    if draft["type"] == "po":
        items = ", ".join(f"{line['qty']} {line['item']}" for line in draft["lines"])
        return f"purchase order to {draft['supplier']}: {items} (total {draft['total_cost']})"
    return f"{draft['discount_pct']}% promo on {draft['item']} batch #{draft['batch_id']}"


def _advance(run: dict, graph_input) -> dict:
    """Run the graph until it finishes, pauses for approval, or fails."""
    writer, max_steps = run["writer"], run["max_steps"]
    status, answer, pending = "ok", "", []
    config = {
        "callbacks": [TraceCallbackHandler(writer)],
        # The max-steps limit. LangGraph raises GraphRecursionError when the
        # graph has run this many steps without finishing.
        "recursion_limit": max_steps,
        # The checkpointer files the run under this id.
        "configurable": {"thread_id": writer.run_id},
    }
    try:
        agent = build_agent(run["approval"], guards=[HarnessGuard(writer, run["guard"])])
        result = agent.invoke(graph_input, config=config)
        last = "" if result.get("__interrupt__") else result["messages"][-1].text
        glitch = writer.tool_calls == 0 and bool(NO_TOOL_GLITCH.search(last))
        if not result.get("__interrupt__") and (not last.strip() or glitch):
            # An empty reply with no tool call, or the gateway glitch described
            # at NO_TOOL_GLITCH. Ask once more before giving up.
            if glitch:
                writer.guard("gateway_retry", detail="the model reported its tools as missing; "
                                                     "asked once more")
            nudge = {"role": "user", "content": NO_TOOL_NUDGE if glitch else EMPTY_REPLY_NUDGE}
            # With a checkpointer the earlier messages are already saved, so
            # only the new one is sent; without one the whole list is sent.
            again = [nudge] if run["approval"] else result["messages"] + [nudge]
            result = agent.invoke({"messages": again}, config=config)

        waiting = result.get("__interrupt__")
        if waiting:
            # The graph stopped inside one or more draft tools.
            status = "waiting_approval"
            pending = [{"id": item.id, "draft": item.value} for item in waiting]
            if not run["findings"]:  # written once, at the first pause
                run["findings"] = _write_findings(agent, config, pending)
        else:
            answer = result["messages"][-1].text
            if not answer.strip():
                status = "error"
                answer = "The model returned an empty reply twice. Please ask again."
    except RunStopped as stop:  # a harness guard: cost limit or a loop
        status, answer = stop.status, str(stop)
    except GraphRecursionError:
        status = "step_limit"
        answer = (
            f"I stopped because I reached the step limit ({max_steps} steps) before "
            "finishing. Any drafts listed below were created, but the analysis is "
            "incomplete. Try a narrower question, or raise the step limit."
        )
    except Exception as exc:  # e.g. gateway not running, bad key, usage limit
        status = "error"
        answer = (
            f"The agent could not finish: {type(exc).__name__}: {exc}\n"
            "If you use SubAPI, check that it is running (npm start in the subAPI folder)."
        )

    if status == "waiting_approval":
        run["pending"] = pending
        _WAITING[writer.run_id] = run
        writer.pause_clock()
        _save_waiting(run)
        summary = writer.summary(status)  # totals so far; the trace is not closed yet
    else:
        summary = writer.run_end(answer, status)
        if run["approval"]:
            try:
                _forget_waiting(writer.run_id, finished=True)
            except Exception:
                pass  # tidying up must never lose the answer
    return {
        "answer": answer,
        "status": status,
        "run_id": writer.run_id,
        "pending": pending,
        "findings": run["findings"],
        "drafts": summary["drafts_created"],
        "trace_path": writer.path.relative_to(writer.path.parent.parent).as_posix(),
        "steps": summary["steps"],
        "model_calls": summary["model_calls"],
        "tool_calls": summary["tool_calls"],
        "tools_used": writer.tools_used,
        "tokens": summary["total_tokens"],
        "cost_usd": summary["cost_usd"],
        "guards": summary["guards"],
        "latency_ms": summary["latency_ms"],
    }


def _write_findings(agent, config: dict, pending: list[dict]) -> str:
    """One extra model call, made while the run is paused: the agent's findings
    so far, for the manager to read before deciding. Returns "" if it fails,
    because the proposals can still be shown without it."""
    try:
        # The paused run's messages, as saved by the checkpointer. The last one
        # is the model's request for the draft tools, which has no results
        # yet, so it is left out.
        messages = agent.get_state(config).values["messages"]
        if getattr(messages[-1], "tool_calls", None):
            messages = messages[:-1]
        proposals = "\n".join(f"- {describe_draft(p['draft'])}. Reason: {p['draft']['reason']}"
                              for p in pending)
        model = make_model()
        reply = model.invoke(
            [SystemMessage(build_system_prompt()), *messages,
             {"role": "user", "content": FINDINGS_REQUEST.format(proposals=proposals)}],
            config={"callbacks": config["callbacks"]},  # so the call is in the trace
        )
        return reply.text.strip()
    except Exception:
        return ""
