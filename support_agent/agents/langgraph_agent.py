"""The support agent on LangGraph: agent node <-> tools node, with per-turn step budget.

    START -> agent --(tool calls?)--> tools -> agent ... --(no tool calls)--> END

Skills mode: the system prompt and the bound tools are rebuilt on every model call from the active
skills (shared tools + active skills' tools). Case mode (AGENT_MODE=case): one fixed prompt and five
fixed tools for the whole conversation. Either way the tools node refuses anything else, in code.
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
from ..tools.guards import record_action
from ..tools import TOOLS
from .llm import chat_model, explain_llm_error
from .prompts import case_prompt, system_prompt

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
BUDGET_REPLY_NOT_NOTED = ("I'm sorry, I couldn't finish sorting this out. Please send your message again, "
                          "or ask to be handed to a person.")  # only if the handoff could not be recorded


BUDGET_REPLY_AFTER_ACTION = ("Your request has been recorded on our side, but I couldn't finish my reply. "
                             "Please ask me again if you'd like the details.")
EMPTY_REPLY = "Sorry, I didn't manage to answer that. Could you send it once more?"


def _text(msg) -> str:
    return msg.text if hasattr(msg, "text") and isinstance(msg.text, str) else str(msg.content)


class SupportAgent:
    """One conversation with one customer. Call `reply()` once per customer message."""

    def __init__(self, settings: Settings, tracer: Tracer, model: str | None = None):
        self.settings = settings
        self.tracer = tracer
        self.model = model or settings.agent_model
        self.session = Session(db_path=settings.db_path, today=settings.store_today, tracer=tracer,
                               confirm_writes=settings.confirm_in_code, mode=settings.agent_mode)
        self.base_llm = chat_model(settings, self.model)
        self._bound: dict[tuple[str, ...], object] = {}  # tool names -> model with those tools bound
        self.turn_model_calls = 0
        self._last_message = ""
        self._budget_reply: str | None = None  # set once this turn's budget stop has been handled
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
            return {"messages": [AIMessage(self._budget_stop("step budget reached"))]}
        self.turn_model_calls += 1
        active = list(self.session.active_skills)
        system = SystemMessage(self._system_prompt(active))
        resp = self._call_model(system, state["messages"], active)
        if not resp.tool_calls and not _text(resp).strip():  # the provider returned nothing: try once more
            self.tracer.log("empty_reply", step=self.tracer.step)
            self.turn_model_calls += 1
            resp = self._call_model(system, state["messages"], active)
            if not resp.tool_calls and not _text(resp).strip():
                resp = AIMessage(EMPTY_REPLY)
        return {"messages": [resp]}

    def _call_model(self, system: SystemMessage, messages: list, active: list[str]):
        with Timer() as t:
            resp = self._llm_for(active).invoke([system, *messages])
        usage = resp.usage_metadata or {}
        self.tracer.model_call(model=self.model, latency_ms=t.ms,
                               input_tokens=usage.get("input_tokens", 0),
                               output_tokens=usage.get("output_tokens", 0),
                               text=_text(resp),
                               tool_calls=[{"name": c["name"], "args": c["args"]} for c in resp.tool_calls])
        return resp

    def _system_prompt(self, active: list[str]) -> str:
        if self.session.mode == "case":  # fixed: the same text on every call of the conversation
            return case_prompt(self.settings.store_today, self.settings.confirm_in_code)
        return system_prompt(self.settings.store_today, active, self.settings.confirm_in_code)

    def _llm_for(self, active: list[str]):
        names = available_tools(active, self.session.mode)
        key = tuple(names)
        if key not in self._bound:
            self._bound[key] = self.base_llm.bind_tools(openai_schemas(names))
        return self._bound[key]

    def _budget_stop(self, why: str) -> str:
        """The turn ran out of steps. The reply promises a follow-up, so record a real handoff (P4),
        once per customer turn, for the person who picks it up."""
        if self._turn_done:  # an action was already carried out this turn: nothing to hand over
            return BUDGET_REPLY_AFTER_ACTION
        if self._budget_reply is None:
            s = self.session
            note = (f"Automatic handoff: {why} before the request was resolved. "
                    f"Last customer message: {self._last_message[:300]}")
            try:
                record_action(s, skill=s.active_skills[-1] if s.active_skills else "", action="escalate",
                              reason="agent could not finish", rule_ids=["P4"], order_id=None, note=note)
                self.tracer.log("budget_handoff", action="escalate", rule_ids=["P4"], reason=why,
                                verified=bool(s.verified_customer_id))
                self._budget_reply = BUDGET_REPLY
            except Exception as e:  # don't promise a follow-up that was not recorded
                self.tracer.log("error", where="budget_handoff", message=f"{type(e).__name__}: {e}")
                self._budget_reply = BUDGET_REPLY_NOT_NOTED
        return self._budget_reply

    def _tools_node(self, state: SupportState) -> dict:
        last = state["messages"][-1]
        # Snapshot: a skill loaded in this batch only unlocks its tools on the next model call,
        # after the model has seen the skill's instructions.
        allowed = available_tools(self.session.active_skills, self.session.mode)
        out = []
        for c in last.tool_calls:
            result = call_tool(self.session, c["name"], c["args"], allowed=allowed)
            if result.get("ok") and c["name"] in TOOLS and TOOLS[c["name"]].writes and not result.get("already_resolved"):
                self._turn_done = True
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
        self._last_message, self._budget_reply, self._turn_done = customer_message, None, False
        self.session.turn += 1  # P3: a write prepared in the previous turn may run now
        try:
            state = self.graph.invoke({"messages": [HumanMessage(customer_message)], "turn": self.session.turn},
                                      self.config)
            last = state["messages"][-1]
            text = last.text if hasattr(last, "text") else str(last.content)
        except GraphRecursionError:
            self.tracer.log("error", where="graph", message="recursion limit reached")
            text = self._budget_stop("graph recursion limit reached")
        except Exception as e:
            reason = explain_llm_error(e, self.settings)
            self.tracer.log("error", where="model_call", message=reason)
            self.session.turn -= 1  # a failed turn doesn't use up the customer's one chance to confirm (P3 expiry)
            text = f"[assistant unavailable] {reason}"
        self.tracer.log("agent_reply", text=text)
        return text
