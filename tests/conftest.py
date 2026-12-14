"""Shared fixtures. Every test gets its own seeded SQLite store and trace folder; no LLM, no network."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest
from langchain_core.messages import AIMessage

from support_agent.config import get_settings
from support_agent.observability.tracing import Tracer
from support_agent.store.seed import seed
from support_agent.tools import Session

TODAY = date(2026, 12, 1)
EMILY = {"email": "emily.carter@example.com", "phone_last4": "4471"}


@pytest.fixture
def settings(tmp_path):
    s = replace(get_settings(), db_path=tmp_path / "store.db", trace_dir=tmp_path / "traces",
                store_today=TODAY, max_steps=4, checkpoint_db=tmp_path / "checkpoints.db",
                llm_base_url="http://127.0.0.1:9/v1",  # nothing listens on port 9
                agent_mode="skills")  # tests choose case mode explicitly, whatever .env says
    seed(s.db_path, TODAY, filler=False)
    return s


@pytest.fixture
def tracer(settings):
    return Tracer(settings.trace_dir, "test", "fake-model", price_in=3.0, price_out=15.0)


@pytest.fixture
def session(settings, tracer):
    return Session(db_path=settings.db_path, today=TODAY, tracer=tracer)


def read_all_evidence(session, order_id: str) -> list[str]:
    """Investigate a claim order the way the agent should: read every source, follow the leads, retry a
    temporary failure once. Returns the sources in the order they were read."""
    from support_agent.skills.claims.tools import EvidenceArgs, decision, get_evidence

    read: list[str] = []
    while (todo := decision(session, order_id).outstanding):
        for source in todo:
            result = get_evidence(session, EvidenceArgs(order_id=order_id, source=source))
            if not result["ok"]:
                assert result.get("temporary"), result
                result = get_evidence(session, EvidenceArgs(order_id=order_id, source=source))
            assert result["ok"], result
            read.append(source)
    return read


def tool_call(name: str, args: dict, n: int = 1) -> dict:
    return {"name": name, "args": args, "id": f"call_{name}_{n}", "type": "tool_call"}


def ai(text: str = "", calls: list[dict] | None = None, tin: int = 100, tout: int = 20) -> AIMessage:
    return AIMessage(content=text, tool_calls=calls or [],
                     usage_metadata={"input_tokens": tin, "output_tokens": tout, "total_tokens": tin + tout})


class FakeChatModel:
    """Stands in for ChatOpenAI: returns scripted AIMessages, records what it was sent."""

    def __init__(self, responses: list[AIMessage] | None = None, error: Exception | None = None):
        self.responses = list(responses or [])
        self.error = error
        self.calls: list[list] = []
        self.bound_tools: list | None = None

    def bind_tools(self, tools):
        self.bound_tools = tools
        return self

    def invoke(self, messages):
        self.calls.append(list(messages))
        if self.error:
            raise self.error
        msg = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        # A fresh copy each time, like a real model: LangGraph de-duplicates messages by id.
        return msg.model_copy(update={"id": None}, deep=True)


@pytest.fixture
def fake_llm(monkeypatch):
    """Patch the LangGraph agent's model factory. Usage: fake = fake_llm([ai(...), ...])."""
    from support_agent.agents import langgraph_agent

    def install(responses=None, error=None) -> FakeChatModel:
        fake = FakeChatModel(responses, error)
        monkeypatch.setattr(langgraph_agent, "chat_model", lambda settings, model=None: fake)
        return fake

    return install
