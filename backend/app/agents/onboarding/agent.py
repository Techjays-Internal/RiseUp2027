"""Onboarding agent: one conversational turn at a time.

Memory:
- Conversation: each onboarding session is a LangGraph thread checkpointed in MongoDB,
  so the agent sees its own earlier turns and tool calls.
- Long-term: the business profile and saved memories are put in the system prompt every turn.
"""

from __future__ import annotations

from beanie import PydanticObjectId
from pydantic import BaseModel

from app.agents.common.builder import build_agent, business_context, last_turn, turn_input
from app.agents.common.checkpointer import onboarding_thread, thread_config
from app.agents.common.memory_tools import build_memory_tools
from app.agents.onboarding.prompts import SYSTEM_PROMPT
from app.agents.onboarding.tools import OnboardingContext, build_tools
from app.schemas.chat import ChatMessage

# A turn is usually: save_profile / remember -> (complete_onboarding) -> reply.
RECURSION_LIMIT = 12
FALLBACK_REPLY = "Sorry, I didn't catch that. Could you say it again?"


class TurnResult(BaseModel):
    reply: str
    completed: bool
    saved_fields: list[str]
    tools_used: list[str]


async def run_turn(
    user_id: PydanticObjectId, session_id: str, history: list[ChatMessage], user_text: str
) -> TurnResult:
    ctx = OnboardingContext(user_id)
    agent = build_agent(
        [*build_tools(ctx), *build_memory_tools(user_id, source="onboarding")],
        SYSTEM_PROMPT + await business_context(user_id),
        persistent=True,
    )
    thread = onboarding_thread(session_id)
    state = await agent.ainvoke(
        {"messages": await turn_input(thread, history, user_text)},
        config=thread_config(thread, RECURSION_LIMIT),
    )
    reply, tools_used = last_turn(state["messages"])
    return TurnResult(
        reply=reply or FALLBACK_REPLY,
        completed=ctx.completed,
        saved_fields=sorted(ctx.saved_fields),
        tools_used=tools_used,
    )
