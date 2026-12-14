"""The planning step: Claude decides the next reply or tool call."""

import os

from langchain_anthropic import ChatAnthropic

from support.tools import TOOLS

SYSTEM_PROMPT = (
    "You are a careful customer support agent. Look up orders before promising refunds "
    "and never reveal another customer's data."
)


def get_model() -> ChatAnthropic:
    return ChatAnthropic(model=os.environ.get("SUPPORT_MODEL", "claude-sonnet"), temperature=0)


def plan_reply(state: dict) -> dict:
    """Ask the model for the next message (text or tool calls)."""
    llm = get_model().bind_tools(TOOLS)
    reply = llm.invoke([("system", SYSTEM_PROMPT), *state["messages"]])
    return {"messages": [reply]}
