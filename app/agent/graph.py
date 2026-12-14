"""The agent as a LangGraph flowchart.

    START -> agent --(asks for a tool)--> tools -> agent -> ... -> END
                  +--(plain answer)----> END

Write tools pause the graph with interrupt(); the UI resumes it with
Command(resume={"approved": ..., "selected": [...]}).

Harness pieces that live here (Week 2):
- context: a frozen system prompt (cached), a date note appended to the chat,
  and server-side clearing of old tool results for long chats (see llm.py);
- loop detection: the same tool with the same arguments may run at most
  LOOP_LIMIT times per user message; further identical calls are refused;
- a step limit per user message (MAX_STEPS).
"""
import json
import re
from collections import Counter

from langchain_core.callbacks import dispatch_custom_event
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agent.llm import bind_tools, get_chat_model
from app.agent.guards import BLOCKED_ANSWER, BLOCKED_TOOL_RESULT, answer_leaks, tool_output_leaks
from app.agent.partial import summarize_results
from app.agent.prompts import DATE_NOTE, build_system_prompt, date_note
from app.agent.schemas import tool_error_message
from app.agent.tools import make_tools
from app.agent.trace import step_cost
from app.config import get_settings
from app.security.auth import CurrentUser

MAX_STEPS = 12   # safety limit on think->tool loops per user message
LOOP_LIMIT = 2   # identical tool calls allowed per user message (1 call + 1 retry)
CACHE = {"type": "ephemeral"}


def _current_turn(messages: list) -> list:
    """Messages since the user's latest message (what this question has done so far)."""
    for i in range(len(messages) - 1, -1, -1):
        if isinstance(messages[i], HumanMessage):
            return messages[i + 1:]
    return messages


def _signature(call: dict) -> tuple:
    return call["name"], json.dumps(call.get("args", {}), sort_keys=True, default=str)


def _needs_date_note(messages: list, today_note: str) -> bool:
    """A new user message, and the chat has no note for today yet (new chat, or a new day)."""
    if not messages or not isinstance(messages[-1], HumanMessage):
        return False
    notes = [m.content for m in messages if isinstance(m, SystemMessage)
             and isinstance(m.content, str) and m.content.startswith(DATE_NOTE)]
    return not notes or notes[-1] != today_note


def run_spend(messages: list, model_name: str) -> tuple[int, float]:
    """Model calls and dollars spent so far on the current user message, from the usage
    that every model reply carries (cache reads and writes priced separately)."""
    calls, usd = 0, 0.0
    for m in _current_turn(messages):
        if isinstance(m, AIMessage) and not m.additional_kwargs.get("budget_stop"):
            calls += 1
            u = m.usage_metadata or {}
            d = u.get("input_token_details") or {}
            write = (d.get("cache_creation") or 0) + (d.get("ephemeral_5m_input_tokens") or 0) \
                + (d.get("ephemeral_1h_input_tokens") or 0)
            usd += step_cost(model_name, u.get("input_tokens", 0), u.get("output_tokens", 0),
                             d.get("cache_read") or 0, write)
    return calls, usd


def _budget_stop_message(messages: list, calls: int, usd: float, reason: str) -> AIMessage:
    """Ends a run cleanly when a budget is reached, WITHOUT losing what was already found:
    every tool result of this question is still in the state, so it is summarised here
    (plain code, no model call) and the answer is clearly marked as partial."""
    turn = _current_turn(messages)
    names = {tc["id"]: tc["name"] for m in turn if isinstance(m, AIMessage) for tc in m.tool_calls}
    found = summarize_results(turn, names)
    lines = [f"**Partial result**: I stopped this request because it reached its {reason} "
             f"({calls} AI steps, about ${usd:.2f}), so the answer below may be incomplete."]
    if found:
        lines += ["", "What I found before stopping:", *[f"- {line}" for line in found]]
    else:
        lines += ["", "Nothing was looked up yet."]
    lines += ["", "Nothing was saved or changed by this stop. Ask again for the rest, or split the request "
                  "into smaller parts."]
    return AIMessage("\n".join(lines), additional_kwargs={"budget_stop": True, "partial": True,
                                                         "results_found": len(found)})


# Fields of write tools that must come from the conversation, never from the model's imagination.
GROUNDED_FIELDS = {"create_employee": ("full_name", "designation", "department", "manager_name", "email"),
                   "update_employee": ("designation", "department", "manager_name", "email")}


def ungrounded_args(call: dict, messages: list) -> dict:
    """Values the model put into a write that appear nowhere in what the user wrote or what a
    tool returned (e.g. Ollama inventing 'Python Developer' for "Add Ravi Shankar"). A value
    counts as grounded if any word of 3+ letters in it, or the whole value, appears in that text,
    so "Priya Sharma" for "his manager is Priya" is fine."""
    fields = GROUNDED_FIELDS.get(call["name"])
    if not fields:
        return {}
    seen = " ".join(str(m.content) for m in messages if isinstance(m, (HumanMessage, ToolMessage))).lower()
    bad = {}
    for f in fields:
        value = str(call.get("args", {}).get(f) or "").strip()
        if not value:
            continue
        words = [w for w in re.findall(r"[a-z0-9@.\-]+", value.lower()) if len(w) >= 3]
        if value.lower() not in seen and not any(w in seen for w in words):
            bad[f] = value
    return bad


def build_agent(user: CurrentUser, llm=None, checkpointer=None):
    tools = make_tools(user)
    base = llm or get_chat_model()
    model = bind_tools(base, tools)
    claude = type(base).__name__ == "ChatAnthropic"
    prompt = build_system_prompt(user)
    # Claude: the tool list + system prompt are identical on every call, so mark them for
    # caching (cache reads cost 5% of normal input on Claude Opus 5.5), and let the API
    # cache the growing conversation automatically (cache_control on the request).
    system = SystemMessage([{"type": "text", "text": prompt, "cache_control": CACHE}] if claude else prompt)
    call_kwargs = {"cache_control": CACHE} if claude else {}
    tool_node = ToolNode(tools, handle_tool_errors=tool_error_message)
    model_name = getattr(base, "model", None) or getattr(base, "model_name", "") or ""

    def agent(state: MessagesState, config):
        messages = state["messages"]
        s = get_settings()
        calls, usd = run_spend(messages, model_name)
        reason = ("step limit" if calls >= s.max_model_calls_per_run
                  else "cost limit" if usd >= s.max_cost_per_run_usd else None)
        if reason:  # stop cleanly: no model call, a plain answer, the graph ends here
            dispatch_custom_event("budget_stop", {"reason": reason, "calls": calls, "usd": round(usd, 4)},
                                  config=config)
            return {"messages": [_budget_stop_message(messages, calls, usd, reason)]}
        note = date_note()
        new = [SystemMessage(note)] if _needs_date_note(messages, note) else []
        reply = model.invoke([system, *messages, *new], **call_kwargs)
        if len(reply.tool_calls) > 1:
            # One tool call at a time, whatever the model: the Confirm flow pauses on ONE action,
            # and a second simultaneous write would get the wrong answer applied to it (found
            # with Ollama, which ignores Claude's parallel_tool_calls flag). Claude is already
            # limited to one call by the API, so this only ever applies to other providers.
            dropped = [tc["name"] for tc in reply.tool_calls[1:]]
            dispatch_custom_event("one_at_a_time", {"kept": reply.tool_calls[0]["name"], "dropped": dropped},
                                  config=config)
            reply = reply.model_copy(update={"tool_calls": reply.tool_calls[:1]})
        if not reply.tool_calls and reply.text:
            # Output validation (last resort; RBAC in the services is the real protection).
            allowed = "\n".join(str(m.content) for m in messages if isinstance(m, (HumanMessage, ToolMessage)))
            leaks = answer_leaks(reply.text, user, allowed)
            if leaks:
                dispatch_custom_event("output_blocked", {"where": "answer", "employees": leaks}, config=config)
                reply = AIMessage(BLOCKED_ANSWER, additional_kwargs={"output_blocked": True},
                                  usage_metadata=reply.usage_metadata, id=reply.id)
        return {"messages": [*new, reply]}  # append-only: earlier turns are never edited

    def _screen(results: list, config) -> list:
        """Withhold any tool result that names an out-of-scope employee by code or email."""
        safe = []
        for m in results:
            leaks = tool_output_leaks(m.content, user) if isinstance(m.content, str) else []
            if leaks:
                dispatch_custom_event("output_blocked", {"where": m.name or "tool", "employees": leaks}, config=config)
                m = m.model_copy(update={"content": BLOCKED_TOOL_RESULT, "status": "error"})
            safe.append(m)
        return safe

    def run_tools(state: MessagesState, config):
        last = state["messages"][-1]
        ungrounded = [(tc, ungrounded_args(tc, state["messages"])) for tc in last.tool_calls]
        ungrounded = [(tc, bad) for tc, bad in ungrounded if bad]
        if ungrounded:
            out = []
            for tc, bad in ungrounded:
                dispatch_custom_event("ungrounded_args", {"name": tc["name"], "fields": bad}, config=config)
                fields = ", ".join(f"{k}={v!r}" for k, v in bad.items())
                out.append(ToolMessage(
                    f"ERROR (ungrounded arguments): {fields} did not come from the user or from any tool "
                    "result. Nothing was run. Do not guess values for a change: ask the user for them.",
                    tool_call_id=tc["id"], name=tc["name"], status="error"))
            rest = [tc for tc in last.tool_calls if tc not in [u[0] for u in ungrounded]]
            if rest:
                trimmed = last.model_copy(update={"tool_calls": rest})
                out += tool_node.invoke({**state, "messages": [*state["messages"][:-1], trimmed]}, config)["messages"]
            return {"messages": _screen(out, config)}
        seen = Counter(_signature(tc) for m in _current_turn(state["messages"][:-1])
                       if isinstance(m, AIMessage) for tc in m.tool_calls)
        blocked = [tc for tc in last.tool_calls if seen[_signature(tc)] >= LOOP_LIMIT]
        if not blocked:
            return {"messages": _screen(tool_node.invoke(state, config)["messages"], config)}
        out = []
        for tc in blocked:
            dispatch_custom_event("loop_blocked", {"name": tc["name"], "args": tc.get("args", {}),
                                                   "times": seen[_signature(tc)]}, config=config)
            out.append(ToolMessage(
                f"ERROR (loop detected): {tc['name']} was already called {seen[_signature(tc)]} times "
                "with exactly these arguments for this question, and the result will not change. "
                "Do not call it again. Answer the user with what you have, or ask them for more information.",
                tool_call_id=tc["id"], name=tc["name"], status="error"))
        allowed = [tc for tc in last.tool_calls if tc not in blocked]
        if allowed:
            trimmed = last.model_copy(update={"tool_calls": allowed})
            out += tool_node.invoke({**state, "messages": [*state["messages"][:-1], trimmed]}, config)["messages"]
        return {"messages": _screen(out, config)}

    g = StateGraph(MessagesState)
    g.add_node("agent", agent)
    g.add_node("tools", run_tools)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=checkpointer or InMemorySaver())


def run_config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS * 2 + 1}
