"""Long-term memory: durable facts the agents learn about a user's business.

Agents write through the `remember` / `forget` tools; every agent sees the most
recent memories in its system prompt; the owner can review and delete them.
"""

from __future__ import annotations

import re

from beanie import PydanticObjectId

from app.core.exceptions import NotFoundError
from app.models.memory import MemoryDocument
from app.repositories import memory_repository
from app.schemas.memory import Memory, MemoryCreate

MAX_MEMORIES_PER_USER = 200
PROMPT_MEMORY_LIMIT = 40


def _key(content: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", content.lower()).strip()


def to_schema(doc: MemoryDocument) -> Memory:
    return Memory(
        id=str(doc.id),
        content=doc.content,
        category=doc.category,
        source=doc.source,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


async def list_memories(user_id: PydanticObjectId, limit: int = 100) -> list[Memory]:
    return [to_schema(m) for m in await memory_repository.list_recent(user_id, limit)]


async def remember(user_id: PydanticObjectId, item: MemoryCreate, source: str) -> Memory:
    content = " ".join(item.content.split())
    doc = await memory_repository.upsert(user_id, content, _key(content), item.category, source)
    if await memory_repository.count(user_id) > MAX_MEMORIES_PER_USER:
        await memory_repository.delete_oldest(user_id, keep=MAX_MEMORIES_PER_USER)
    return to_schema(doc)


async def forget(user_id: PydanticObjectId, memory_id: str) -> None:
    if not await memory_repository.delete(user_id, memory_id):
        raise NotFoundError("Memory not found.")


async def prompt_block(user_id: PydanticObjectId) -> str:
    """Memories formatted for a system prompt (newest first), with ids so agents can `forget` them."""
    memories = await memory_repository.list_recent(user_id, PROMPT_MEMORY_LIMIT)
    if not memories:
        return "Long-term memory: (empty)"
    lines = [f"- [{m.id}] ({m.category}) {m.content}" for m in memories]
    return "Long-term memory about this business (newest first):\n" + "\n".join(lines)
