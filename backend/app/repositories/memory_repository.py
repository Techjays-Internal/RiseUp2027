"""Data access for long-term agent memories (Beanie). Scoped to the owner."""

from __future__ import annotations

from beanie import PydanticObjectId
from beanie.operators import Set

from app.models.memory import MemoryDocument as Memory
from app.utils.ids import parse_id
from app.utils.time import utcnow


async def list_recent(user_id: PydanticObjectId, limit: int = 50) -> list[Memory]:
    return await Memory.find(Memory.user_id == user_id).sort(-Memory.updated_at).limit(limit).to_list()


async def count(user_id: PydanticObjectId) -> int:
    return await Memory.find(Memory.user_id == user_id).count()


async def upsert(user_id: PydanticObjectId, content: str, content_key: str, category: str, source: str) -> Memory:
    """Insert, or refresh an identical memory instead of duplicating it."""
    existing = await Memory.find_one(Memory.user_id == user_id, Memory.content_key == content_key)
    if existing:
        await existing.update(Set({Memory.category: category, Memory.updated_at: utcnow(), Memory.content: content}))
        return await Memory.get(existing.id)
    return await Memory(
        user_id=user_id, content=content, content_key=content_key, category=category, source=source
    ).insert()


async def delete(user_id: PydanticObjectId, memory_id: str) -> bool:
    oid = parse_id(memory_id)
    if oid is None:
        return False
    result = await Memory.find(Memory.id == oid, Memory.user_id == user_id).delete()
    return bool(result and result.deleted_count)


async def delete_oldest(user_id: PydanticObjectId, keep: int) -> None:
    stale = await Memory.find(Memory.user_id == user_id).sort(-Memory.updated_at).skip(keep).to_list()
    for m in stale:
        await m.delete()
