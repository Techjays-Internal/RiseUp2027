from fastapi import APIRouter, Depends, Query, status

from app.controllers import memory_controller
from app.models.user import UserDocument
from app.routes.deps import current_user
from app.schemas.memory import Memory

router = APIRouter(prefix="/memories", tags=["memory"])


@router.get("", response_model=list[Memory])
async def list_memories(
    limit: int = Query(100, ge=1, le=200), user: UserDocument = Depends(current_user)
) -> list[Memory]:
    """What the assistants remember about this business (newest first)."""
    return await memory_controller.list_all(user, limit)


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(memory_id: str, user: UserDocument = Depends(current_user)) -> None:
    await memory_controller.delete(user, memory_id)
