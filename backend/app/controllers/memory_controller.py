from app.models.user import UserDocument
from app.schemas.memory import Memory
from app.services import memory_service


async def list_all(user: UserDocument, limit: int) -> list[Memory]:
    return await memory_service.list_memories(user.id, limit)


async def delete(user: UserDocument, memory_id: str) -> None:
    await memory_service.forget(user.id, memory_id)
