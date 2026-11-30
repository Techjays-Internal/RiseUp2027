"""Chat assistant (Data Analyst): answers questions, with any uploaded files attached as context.

Memory:
- Conversation: one LangGraph thread per chat session, checkpointed in MongoDB, so follow-ups
  ("and last month?") resolve against earlier turns and tool results, across restarts.
- Long-term: business profile + memories in the system prompt; `remember` / `forget` tools.
"""

from __future__ import annotations

from beanie import PydanticObjectId
from pydantic import BaseModel

from app.agents.common.builder import build_agent, business_context, last_turn, tool_call_args, turn_input
from app.agents.common.checkpointer import data_chat_thread, thread_config
from app.agents.common.memory_tools import build_memory_tools
from app.agents.data_analyst.prompts import system_prompt
from app.agents.data_analyst.tools import AnalystContext, build_tools
from app.schemas.chat import ChatMessage

RECURSION_LIMIT = 16  # room for run_python retries
FALLBACK_REPLY = "Sorry, I couldn't work that out. Could you rephrase the question?"


class AnalystAnswer(BaseModel):
    reply: str
    tools_used: list[str]
    code: list[str] = []
    images: list[str] = []  # base64 PNG
    procurement_runs: list[str] = []


async def answer(
    user_id: PydanticObjectId,
    session_id: str,
    ctx: AnalystContext,
    history: list[ChatMessage],
    question: str,
    files: list[dict],
) -> AnalystAnswer:
    agent = build_agent(
        [*build_tools(ctx), *build_memory_tools(user_id, source="data_analyst")],
        system_prompt(
            await business_context(user_id),
            files,
            [{"file": p.filename, "items": [f"{ln.item} x{ln.quantity:g} {ln.unit or ''}".strip() for ln in p.lines][:40]} for p in ctx.purchase_lists],
        ),
        persistent=True,
    )
    thread = data_chat_thread(session_id)
    state = await agent.ainvoke(
        {"messages": await turn_input(thread, history, question)},
        config=thread_config(thread, RECURSION_LIMIT),
    )
    reply, tools_used = last_turn(state["messages"])
    code = tool_call_args(state["messages"], "run_python", "code")
    return AnalystAnswer(reply=reply or FALLBACK_REPLY, tools_used=tools_used, code=code, images=ctx.images[:4], procurement_runs=ctx.runs)
