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
"""

import functools
import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command, interrupt

from shop_agent import tools as shop_tools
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

FINDINGS_REQUEST = """You are about to ask the manager to approve the proposals listed below. Nothing
has been saved or approved yet.

Before they decide, write your findings for the manager, from the tool results
above: what needs action and why, with the numbers, and what you checked that
needs no action. Do not call any tool. Do not say that a draft, order or promo
has been created, saved or approved. Do not ask the manager a question: the
approve and reject buttons are shown right below your text.

Proposals waiting for a decision:
{proposals}"""

# The checkpointer stores each paused run, in memory, under its run id.
# (Restarting the program forgets them; a database-backed one would not.)
_CHECKPOINTER = InMemorySaver()
_WAITING = {}  # run_id -> the run's writer, settings and pending proposals


def build_agent(approval: bool = False):
    model_name = os.getenv("MODEL")
    if not model_name:
        raise RuntimeError("MODEL is not set. Copy .env.example to .env first.")
    # init_chat_model picks the provider from the "provider:model" prefix.
    # The API key and base URL come from the environment (OPENAI_API_KEY,
    # OPENAI_BASE_URL). No temperature/max_tokens: SubAPI rejects them.
    model = init_chat_model(model_name, timeout=180, max_retries=2)
    if approval:
        return create_agent(model, tools=APPROVAL_TOOLS, system_prompt=build_system_prompt(),
                            checkpointer=_CHECKPOINTER)
    return create_agent(model, tools=TOOLS, system_prompt=build_system_prompt())


def run_agent(question: str, verbose: bool = False, max_steps: int | None = None,
              on_event=None, approval: bool = False) -> dict:
    """Run one question through the agent. Never raises; returns a summary dict:
    answer, status, drafts, trace_path, steps, tool_calls, tokens, latency_ms.

    With approval=True the result can have status "waiting_approval". Then
    `pending` lists the proposals, each {"id", "draft"}; pass the manager's
    decisions to resume_agent() to continue.
    """
    max_steps = max_steps or int(os.getenv("MAX_STEPS", DEFAULT_MAX_STEPS))
    # on_event: optional function that receives each trace event as it happens.
    writer = TraceWriter(question, os.getenv("MODEL", "unknown"), verbose=verbose,
                         on_event=on_event)
    run = {"writer": writer, "max_steps": max_steps, "approval": approval, "pending": [],
           "findings": ""}
    return _advance(run, {"messages": [{"role": "user", "content": question}]})


def resume_agent(run_id: str, decisions: dict, on_event=None) -> dict:
    """Continue a run that is waiting for approval.

    decisions maps each pending proposal's id to
    {"action": "approve" or "reject", "note": "optional text for the agent"}.
    Returns the same kind of dict as run_agent (and may be waiting again, if
    the agent made a revised proposal after a rejection).
    """
    run = _WAITING.pop(run_id, None)
    if run is None:
        return {"answer": "This run is no longer waiting for a decision (the program was "
                          "restarted, or it was already answered). Please ask again.",
                "status": "error", "run_id": run_id, "pending": [], "findings": "", "drafts": [],
                "trace_path": "", "steps": 0, "model_calls": 0, "tool_calls": 0,
                "tools_used": [], "tokens": 0, "latency_ms": 0}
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
        agent = build_agent(run["approval"])
        result = agent.invoke(graph_input, config=config)
        if not result.get("__interrupt__") and not result["messages"][-1].text.strip():
            # An empty reply with no tool call. Ask once more before giving up.
            nudge = {"role": "user", "content": EMPTY_REPLY_NUDGE}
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
        summary = writer.summary(status)  # totals so far; the trace is not closed yet
    else:
        summary = writer.run_end(answer, status)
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
        model = init_chat_model(os.getenv("MODEL"), timeout=180, max_retries=2)
        reply = model.invoke(
            [SystemMessage(build_system_prompt()), *messages,
             {"role": "user", "content": FINDINGS_REQUEST.format(proposals=proposals)}],
            config={"callbacks": config["callbacks"]},  # so the call is in the trace
        )
        return reply.text.strip()
    except Exception:
        return ""
