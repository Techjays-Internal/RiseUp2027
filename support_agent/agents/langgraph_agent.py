"""The support agent on LangGraph: agent node <-> tools node, with per-turn step budget.

    START -> agent --(tool calls?)--> tools -> agent ... --(no tool calls)--> END

Skills: the system prompt and the bound tools are rebuilt on every model call from the active
skills (shared tools + active skills' tools). The tools node refuses anything else, in code.
Conversation state (messages, who is verified, failed attempts, active skills) lives in the graph
state, saved by a checkpointer: SQLite by default (CHECKPOINT_DB), so a conversation survives a restart.
One thread per conversation; the thread id is the tracer's run id.
"""

from __future__ import annotations

import json
import sqlite3
import threading

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph

from ..config import Settings
from ..observability.tracing import Timer, Tracer
from ..tools import Session, available_tools, call_tool, openai_schemas
from .llm import chat_model, explain_llm_error
from .prompts import system_prompt

class SupportState(MessagesState):
    verified_customer_id: str | None
    failed_verifications: int
    active_skills: list[str]
    turn: int
    proposals: dict[str, int]


_SAVERS: dict[str, BaseCheckpointSaver] = {}
_SAVERS_LOCK = threading.Lock()


def checkpointer(settings: Settings) -> BaseCheckpointSaver:
    """One saver per database file, shared by every conversation in this process."""
    key = str(settings.checkpoint_db or ":memory:")
    with _SAVERS_LOCK:
        if key not in _SAVERS:
            if settings.checkpoint_db is None:
                _SAVERS[key] = InMemorySaver()
            else:
                settings.checkpoint_db.parent.mkdir(parents=True, exist_ok=True)
                _SAVERS[key] = SqliteSaver(sqlite3.connect(settings.checkpoint_db, check_same_thread=False))
        return _SAVERS[key]


def has_conversation(settings: Settings, thread_id: str) -> bool:
    """True if a saved conversation exists for this thread (so it can be resumed)."""
    return checkpointer(settings).get_tuple({"configurable": {"thread_id": thread_id}}) is not None


BUDGET_REPLY = ("I'm sorry, I couldn't finish sorting this out. I've noted your case "
                "and a colleague will follow up.")


class SupportAgent:
    """One conversation with one customer. Call `reply()` once per customer message."""

    def __init__(self, settings: Settings, tracer: Tracer, model: str | None = None):
        self.settings = settings
        self.tracer = tracer
        self.model = model or settings.agent_model
        self.session = Session(db_path=settings.db_path, today=settings.store_today, tracer=tracer,
                               confirm_writes=settings.confirm_in_code)
        self.base_llm = chat_model(settings, self.model)
        self._bound: dict[tuple[str, ...], object] = {}  # active skills -> model with those tools
        self.turn_model_calls = 0
        self.graph = self._build()
        self.config = {"configurable": {"thread_id": tracer.run_id},
                       "recursion_limit": settings.max_steps * 2 + 5}
        self.resumed = self._restore()

    def _restore(self) -> bool:
        """Load a saved conversation's state into the session. Returns True if there was one."""
        values = self.graph.get_state(self.config).values
        if not values.get("messages"):
            return False
        self.session.verified_customer_id = values.get("verified_customer_id")
        self.session.failed_verifications = values.get("failed_verifications", 0)
        self.session.active_skills = list(values.get("active_skills", []))
        self.session.turn = values.get("turn", 0)
        self.session.proposals = dict(values.get("proposals", {}))
        self.tracer.log("resumed", messages=len(values["messages"]),
                        verified=bool(self.session.verified_customer_id),
                        active_skills=self.session.active_skills)
        return True

    # ---- graph -----------------------------------------------------------
    def _build(self):
        g = StateGraph(SupportState)
        g.add_node("agent", self._agent_node)
        g.add_node("tools", self._tools_node)
        g.add_edge(START, "agent")
        g.add_conditional_edges("agent", self._route, {"tools": "tools", END: END})
        g.add_edge("tools", "agent")
        return g.compile(checkpointer=checkpointer(self.settings))

    def _agent_node(self, state: SupportState) -> dict:
        if self.turn_model_calls >= self.settings.max_steps:  # stop cleanly, don't crash
            self.tracer.log("error", where="agent", message=f"step budget ({self.settings.max_steps}) reached")
            return {"messages": [AIMessage(BUDGET_REPLY)]}
        self.turn_model_calls += 1
        active = list(self.session.active_skills)
        system = SystemMessage(system_prompt(self.settings.store_today, active, self.settings.confirm_in_code))
        with Timer() as t:
            resp = self._llm_for(active).invoke([system, *state["messages"]])
        usage = resp.usage_metadata or {}
        self.tracer.model_call(model=self.model, latency_ms=t.ms,
                               input_tokens=usage.get("input_tokens", 0),
                               output_tokens=usage.get("output_tokens", 0),
                               text=resp.text if hasattr(resp, "text") else str(resp.content),
                               tool_calls=[{"name": c["name"], "args": c["args"]} for c in resp.tool_calls])
        return {"messages": [resp]}

    def _llm_for(self, active: list[str]):
        key = tuple(active)
        if key not in self._bound:
            self._bound[key] = self.base_llm.bind_tools(openai_schemas(available_tools(active)))
        return self._bound[key]

    def _tools_node(self, state: SupportState) -> dict:
        last = state["messages"][-1]
        # Snapshot: a skill loaded in this batch only unlocks its tools on the next model call,
        # after the model has seen the skill's instructions.
        allowed = available_tools(self.session.active_skills)
        out = []
        for c in last.tool_calls:
            result = call_tool(self.session, c["name"], c["args"], allowed=allowed)
            out.append(ToolMessage(content=json.dumps(result, default=str), tool_call_id=c["id"], name=c["name"]))
        s = self.session  # tools may have verified the customer or loaded a skill: save it with the messages
        return {"messages": out, "verified_customer_id": s.verified_customer_id,
                "failed_verifications": s.failed_verifications, "active_skills": list(s.active_skills),
                "turn": s.turn, "proposals": dict(s.proposals)}

    @staticmethod
    def _route(state: SupportState) -> str:
        last = state["messages"][-1]
        return "tools" if getattr(last, "tool_calls", None) else END

    # ---- public ----------------------------------------------------------
    def reply(self, customer_message: str) -> str:
        self.tracer.log("user_message", text=customer_message)
        self.turn_model_calls = 0
        self.session.turn += 1  # P3: a write prepared in an earlier turn may run now
        try:
            state = self.graph.invoke({"messages": [HumanMessage(customer_message)], "turn": self.session.turn},
                                      self.config)
            last = state["messages"][-1]
            text = last.text if hasattr(last, "text") else str(last.content)
        except GraphRecursionError:
            self.tracer.log("error", where="graph", message="recursion limit reached")
            text = BUDGET_REPLY
        except Exception as e:
            reason = explain_llm_error(e, self.settings)
            self.tracer.log("error", where="model_call", message=reason)
            text = f"[assistant unavailable] {reason}"
        self.tracer.log("agent_reply", text=text)
        return text
