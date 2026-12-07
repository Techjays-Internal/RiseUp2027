"""In-memory chat sessions for the API: one agent (and one trace) per conversation."""

from __future__ import annotations

import re
import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Callable, Protocol

from ..config import Settings
from ..observability.tracing import Tracer
from ..store.database import connect
from ..tools import Session
from ..tools.guards import resolution_label

MAX_SESSIONS = 50
SESSION_ID = re.compile(r"^[0-9a-f]{12}$")


class ChatAgent(Protocol):
    """What the API needs from an agent (SupportAgent, or a fake in tests)."""
    settings: Settings
    tracer: Tracer
    session: Session

    def reply(self, customer_message: str) -> str: ...


AgentFactory = Callable[[Settings, Tracer], ChatAgent]


def default_agent_factory(settings: Settings, tracer: Tracer) -> ChatAgent:
    from ..agents.langgraph_agent import SupportAgent  # imported lazily: pulls in LangChain
    return SupportAgent(settings, tracer)


@dataclass
class ChatSession:
    id: str
    agent: ChatAgent
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def tracer(self) -> Tracer:
        return self.agent.tracer

    def stage(self) -> dict:
        """Where the case is: NEW -> VERIFIED -> RESOLVED (with the action taken)."""
        with connect(self.agent.settings.db_path) as conn:
            row = conn.execute("SELECT order_id, action, status, skill FROM actions WHERE run_id = ? "
                               "ORDER BY id DESC LIMIT 1", (self.agent.session.run_id,)).fetchone()
        if row:
            return {"code": "RESOLVED", "label": "Resolved", "order_id": row["order_id"],
                    "action": resolution_label(row["action"], row["status"]), "skill": row["skill"] or None}
        if self.agent.session.verified_customer_id:
            return {"code": "VERIFIED", "label": "Verified", "action": None, "order_id": None}
        return {"code": "NEW", "label": "New", "action": None, "order_id": None}


def default_can_resume(settings: Settings, session_id: str) -> bool:
    from ..agents.langgraph_agent import has_conversation
    return has_conversation(settings, session_id)


class SessionStore:
    def __init__(self, settings: Settings, agent_factory: AgentFactory | None = None,
                 can_resume: Callable[[Settings, str], bool] | None = None):
        self.settings = settings
        self.agent_factory = agent_factory or default_agent_factory
        self._can_resume = can_resume or (default_can_resume if agent_factory is None else (lambda s, i: False))
        self._sessions: OrderedDict[str, ChatSession] = OrderedDict()
        self._lock = threading.Lock()

    def can_resume(self, session_id: str) -> bool:
        return self._can_resume(self.settings, session_id)

    def __len__(self) -> int:
        return len(self._sessions)

    def get_or_create(self, session_id: str | None) -> ChatSession:
        with self._lock:
            if session_id and session_id in self._sessions:
                self._sessions.move_to_end(session_id)
                return self._sessions[session_id]
            # Not in memory (e.g. the server restarted): resume it if a saved conversation exists.
            resume = bool(session_id and SESSION_ID.match(session_id) and self.can_resume(session_id))
            sid = session_id if resume else uuid.uuid4().hex[:12]
            tracer = Tracer(self.settings.trace_dir, mode="api_chat", model=self.settings.agent_model,
                            price_in=self.settings.price_input_per_mtok,
                            price_out=self.settings.price_output_per_mtok, run_id=sid,
                            meta={"session_id": sid, "resumed": resume})
            session = ChatSession(id=sid, agent=self.agent_factory(self.settings, tracer))
            self._sessions[sid] = session
            while len(self._sessions) > MAX_SESSIONS:
                _, old = self._sessions.popitem(last=False)
                old.tracer.end(status="evicted")
            return session
