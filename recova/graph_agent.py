"""Recova on LangGraph.

Graph:  START -> agent --(tool calls?)--> tools -> agent ... --(no tool calls)--> END
State is the message list, kept per call by a checkpointer (thread_id = call),
so each borrower message continues the same conversation.
The tools node runs the same `dispatch()` as the raw loop, so lender rules are
enforced in code identically. Every model and tool call is written to the trace.
"""

from __future__ import annotations

import json
import time

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph

from . import config
from .prompts import CALL_CONNECTED, system_prompt
from .raw_loop import FALLBACK
from .tools import CallSession, dispatch, openai_tools
from .trace import Trace


class GraphAgent:
    impl = "langgraph"

    def __init__(self, session: CallSession, trace: Trace):
        self.s, self.trace = session, trace
        llm = ChatOpenAI(model=config.MODEL, base_url=config.BASE_URL, api_key=config.API_KEY,
                         max_retries=2, timeout=180)
        self.llm = llm.bind_tools(openai_tools())
        self.system = SystemMessage(system_prompt(session))

        g = StateGraph(MessagesState)
        g.add_node("agent", self._agent_node)
        g.add_node("tools", self._tools_node)
        g.add_edge(START, "agent")
        g.add_conditional_edges("agent", lambda st: "tools" if st["messages"][-1].tool_calls else END, ["tools", END])
        g.add_edge("tools", "agent")
        self.graph = g.compile(checkpointer=InMemorySaver())
        # One graph step per node visit; MAX_STEPS model calls need 2*MAX_STEPS node visits.
        self.run_cfg = {"configurable": {"thread_id": f"{session.account_id}-{trace.run_id}"},
                        "recursion_limit": 2 * config.MAX_STEPS}

    def _agent_node(self, state: MessagesState) -> dict:
        t0 = time.perf_counter()
        msg: AIMessage = self.llm.invoke([self.system, *state["messages"]])
        u = msg.usage_metadata or {}
        self.trace.model_call((time.perf_counter() - t0) * 1000, u.get("input_tokens"), u.get("output_tokens"),
                              [{"name": c["name"], "arguments": json.dumps(c["args"])} for c in msg.tool_calls],
                              msg.content or None)
        return {"messages": [msg]}

    def _tools_node(self, state: MessagesState) -> dict:
        out = []
        for c in state["messages"][-1].tool_calls:
            t0 = time.perf_counter()
            result = dispatch(self.s, c["name"], c["args"])
            self.trace.tool_call(c["name"], c["args"], result, (time.perf_counter() - t0) * 1000)
            out.append(ToolMessage(content=json.dumps(result), tool_call_id=c["id"]))
        return {"messages": out}

    def open_call(self) -> str:
        return self._turn(CALL_CONNECTED)

    def respond(self, borrower_text: str) -> str:
        self.trace.borrower(borrower_text)
        return self._turn(borrower_text)

    def _turn(self, user_text: str) -> str:
        try:
            state = self.graph.invoke({"messages": [HumanMessage(user_text)]}, self.run_cfg)
        except GraphRecursionError:
            self.trace.note(f"max steps ({config.MAX_STEPS}) reached; stopping this turn")
            self.trace.agent(FALLBACK)
            return FALLBACK
        except Exception as e:  # gateway errors: stop this turn cleanly, keep the call alive
            self.trace.note(f"turn stopped: {type(e).__name__}: {e}")
            self.trace.agent(FALLBACK)
            return FALLBACK
        text = state["messages"][-1].content
        text = text if isinstance(text, str) else " ".join(p.get("text", "") for p in text if isinstance(p, dict))
        text = text.strip()
        self.trace.agent(text)
        return text
