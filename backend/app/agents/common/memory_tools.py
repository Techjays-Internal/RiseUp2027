"""`remember` / `forget` tools: let any agent write to the user's long-term memory."""

from __future__ import annotations

import json

from beanie import PydanticObjectId
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.core.exceptions import NotFoundError
from app.schemas.memory import MemoryCreate
from app.services import memory_service

MEMORY_GUIDANCE = """
Long-term memory:
- Call `remember` when the owner tells you something durable that will matter in future conversations and is
  NOT already in the business profile: why demand changes (market day, payday, school holidays, weather),
  supplier lead times, standing preferences ("never run out of milk", "keep orders conservative"),
  recurring events, or their feedback on past advice. One short fact per call.
- Don't store one-off numbers, things already in the profile, or anything sensitive (passwords, card numbers).
- If a memory below is wrong or outdated, call `forget` with its id (then `remember` the corrected fact).
- Use the memories below when answering; mention them when they change your advice.
"""


class _ForgetArgs(BaseModel):
    memory_id: str = Field(description="The id shown in [brackets] in the memory list")


def build_memory_tools(user_id: PydanticObjectId, source: str) -> list[BaseTool]:
    async def remember(**kwargs) -> str:
        memory = await memory_service.remember(user_id, MemoryCreate.model_validate(kwargs), source)
        return json.dumps({"remembered": memory.content, "id": memory.id})

    async def forget(memory_id: str) -> str:
        try:
            await memory_service.forget(user_id, memory_id)
        except NotFoundError:
            return json.dumps({"forgotten": False, "error": "No memory with that id."})
        return json.dumps({"forgotten": True})

    return [
        StructuredTool.from_function(
            coroutine=remember,
            name="remember",
            description="Save one durable fact about this business to long-term memory (shared with all assistants).",
            args_schema=MemoryCreate,
        ),
        StructuredTool.from_function(
            coroutine=forget,
            name="forget",
            description="Delete a long-term memory that is wrong or outdated.",
            args_schema=_ForgetArgs,
        ),
    ]
