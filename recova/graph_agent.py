"""Recova on LangGraph.

Graph:  START -> agent --(tool calls?)--> tools --(turn over?)--> agent ... --> END
State is the message list, kept per call by a checkpointer (thread_id = call),
so each borrower message continues the same conversation.
Every model call and tool call goes through the same Harness as the raw loop
(recova/harness.py): retries, budgets, guards, context trimming. The model sees
a trimmed view of the history; the checkpoint keeps all of it.
"""

from __future__ import annotations

import json
from functools import partial

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph

from . import config
from .harness import NUDGE_END_CALL, Harness, StopCall, StopTurn
from .prompts import CALL_CONNECTED, system_prompt
from .tools import CallSession, openai_tools
from .trace import Trace


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return " ".join(p.get("text", "") for p in content if isinstance(p, dict))


class GraphAgent:
    impl = "langgraph"

    def __init__(self, session: CallSession, trace: Trace, harness: Harness | None = None):
        self.s, self.trace = session, trace
        self.h = harness or Harness(session, trace)
        tools = openai_tools()
        self.llms = [(name, model, ChatOpenAI(model=model, base_url=base, api_key=key, max_retries=0,
                                              timeout=config.MODEL_TIMEOUT_S).bind_tools(tools))
                     for name, base, key, model in config.endpoints()]
        self.system = SystemMessage(system_prompt(session))

        g = StateGraph(MessagesState)
        g.add_node("agent", self._agent_node)
        g.add_node("tools", self._tools_node)
        g.add_edge(START, "agent")
        g.add_conditional_edges("agent", lambda st: "tools" if st["messages"][-1].tool_calls else END, ["tools", END])
        g.add_conditional_edges("tools", self._after_tools, ["agent", END])
        self.graph = g.compile(checkpointer=InMemorySaver())
        # The harness enforces MAX_STEPS; the recursion limit is only a backstop.
        self.run_cfg = {"configurable": {"thread_id": f"{session.account_id}-{trace.run_id}"},
                        "recursion_limit": 2 * config.MAX_STEPS + 6}

    def _agent_node(self, state: MessagesState) -> dict:
        view = self.h.trim([self.system, *state["messages"]])
        msg, latency, ep = self.h.call_model([(name, partial(llm.invoke, view)) for name, _, llm in self.llms])
        model = next(m for n, m, _ in self.llms if n == ep)
        u = msg.usage_metadata or {}
        self.h.log_model(latency, u.get("input_tokens"), u.get("output_tokens"),
                         [{"name": c["name"], "arguments": json.dumps(c["args"])} for c in msg.tool_calls],
                         _text(msg.content) or None, model, ep)
        return {"messages": [msg]}

    def _tools_node(self, state: MessagesState) -> dict:
        out = []
        for c in state["messages"][-1].tool_calls:
            result = self.h.run_tool(c["name"], c["args"])
            out.append(ToolMessage(content=json.dumps(result), tool_call_id=c["id"]))
        return {"messages": out}

    def _after_tools(self, state: MessagesState) -> str:
        if self.h.stop_turn_reason:
            return END
        ai = next(m for m in reversed(state["messages"]) if isinstance(m, AIMessage))
        if self.s.ended and _text(ai.content).strip():
            return END  # the closing line came with end_call: no extra model call needed
        return "agent"

    def open_call(self) -> str:
        return self._turn(CALL_CONNECTED, borrower=False)

    def respond(self, borrower_text: str) -> str:
        self.trace.borrower(borrower_text)
        return self._turn(borrower_text, borrower=True)

    def _history(self) -> list:
        snap = self.graph.get_state(self.run_cfg)
        return list(snap.values.get("messages", [])) if snap and snap.values else []

    def _turn(self, user_text: str, borrower: bool) -> str:
        h = self.h
        h.start_turn(borrower, user_text if borrower else "")
        inp = user_text
        spoken = None  # a goodbye already given while the model is told to call end_call
        try:
            while True:
                n0 = len(self._history())
                self.graph.invoke({"messages": [HumanMessage(inp)]}, self.run_cfg)
                if h.stop_turn_reason:
                    raise StopTurn("loop", h.stop_turn_reason)
                new = self._history()[n0:]
                last = new[-1] if new else None
                final = _text(last.content) if isinstance(last, AIMessage) and not last.tool_calls else ""
                nudge = h.nudge_for(final) if not (last is not None and isinstance(last, ToolMessage)) else None
                if nudge:  # empty reply, invented outage, or goodbye without end_call: one note to the model
                    if nudge == NUDGE_END_CALL:
                        spoken = final.strip()
                    inp = nudge
                    continue
                break
            text = spoken or h.reply(final, [_text(m.content) for m in new if isinstance(m, AIMessage)])
        except GraphRecursionError:
            text = h.stop_turn(StopTurn("max_steps", "graph recursion limit reached"))
        except StopTurn as e:
            text = h.stop_turn(e)
        except StopCall as e:
            text = h.stop_call(e)
        h.said(text)
        self.trace.agent(text)
        h.save()
        return text
