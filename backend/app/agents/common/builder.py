"""Shared helpers for building and running the agents."""

from __future__ import annotations

import json
from collections.abc import Sequence

from beanie import PydanticObjectId
from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool

from app.agents.common.checkpointer import get_checkpointer, has_thread
from app.core.config import settings
from app.schemas.chat import ChatMessage
from app.services import business_service, llm_service, memory_service
from app.utils.time import time_context

# Long conversations: once a thread passes SUMMARY_TRIGGER messages, older ones are
# summarised into one message (keeping the most recent SUMMARY_KEEP verbatim).
SUMMARY_TRIGGER = 40
SUMMARY_KEEP = 16


def build_agent(tools: Sequence[BaseTool], system_prompt: str, *, persistent: bool):
    """A LangGraph tool-calling agent. `persistent` = checkpointed in MongoDB, with summarisation."""
    model = llm_service.get_chat_model()
    if not persistent:
        return create_agent(model=model, tools=list(tools), system_prompt=system_prompt)
    return create_agent(
        model=model,
        tools=list(tools),
        system_prompt=system_prompt,
        checkpointer=get_checkpointer(),
        middleware=[
            SummarizationMiddleware(
                model=model, trigger=("messages", SUMMARY_TRIGGER), keep=("messages", SUMMARY_KEEP)
            )
        ],
    )


async def business_context(user_id: PydanticObjectId) -> str:
    """Profile + long-term memories, formatted for any agent's system prompt."""
    profile = await business_service.get_agent_context(user_id)
    profile_text = json.dumps(profile, ensure_ascii=False, default=str) if profile else "(not set up yet)"
    memories = await memory_service.prompt_block(user_id)
    return f"\nApp: {settings.app_name}\n{time_context()}\nBusiness profile: {profile_text}\n{memories}\n"


async def turn_input(thread_id: str, history: list[ChatMessage], text: str) -> list[BaseMessage]:
    """Messages to send this turn. A thread that already has a checkpoint only needs the new
    message; a brand-new thread is seeded from the stored chat (e.g. the greeting)."""
    if await has_thread(thread_id):
        return [HumanMessage(text)]
    seeded = [HumanMessage(m.content) if m.role == "user" else AIMessage(m.content) for m in history[-20:]]
    return [*seeded, HumanMessage(text)]


def tool_call_args(messages: list[BaseMessage], tool_name: str, arg: str) -> list[str]:
    """Values of one argument across this turn's calls to a tool (e.g. the code passed to run_python)."""
    start = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    return [
        str(call["args"].get(arg, ""))
        for m in messages[start + 1 :]
        if isinstance(m, AIMessage)
        for call in m.tool_calls
        if call["name"] == tool_name and call["args"].get(arg)
    ]


def last_turn(messages: list[BaseMessage]) -> tuple[str | None, list[str]]:
    """Final reply text and tools used since the latest human message."""
    start = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    turn = messages[start + 1 :]
    tools = list(dict.fromkeys(m.name for m in turn if isinstance(m, ToolMessage) and m.name))
    final = next((m for m in reversed(turn) if isinstance(m, AIMessage) and m.text.strip()), None)
    return (final.text.strip() if final else None), tools
