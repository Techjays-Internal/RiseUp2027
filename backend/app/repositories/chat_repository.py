"""Data access for chat sessions (Beanie). Scoped to the owner."""

from __future__ import annotations

from typing import Any

from beanie import PydanticObjectId
from beanie.operators import Push, Set

from app.models.chat_session import ChatSessionDocument as Chat
from app.models.chat_session import ChatSessionListView
from app.schemas.chat import ChatMessage
from app.utils.ids import parse_id
from app.utils.time import utcnow


async def list_for_user(user_id: PydanticObjectId, limit: int = 100) -> list[ChatSessionListView]:
    return await Chat.find(Chat.user_id == user_id).sort(-Chat.updated_at).limit(limit).project(ChatSessionListView).to_list()


async def create(
    user_id: PydanticObjectId, dataset_ids: list[PydanticObjectId], purchase_list_ids: list[PydanticObjectId] | None = None
) -> Chat:
    return await Chat(user_id=user_id, dataset_ids=dataset_ids, purchase_list_ids=purchase_list_ids or []).insert()


async def get(user_id: PydanticObjectId, session_id: str) -> Chat | None:
    oid = parse_id(session_id)
    if oid is None:
        return None
    return await Chat.find_one(Chat.id == oid, Chat.user_id == user_id)


async def append(session: Chat, messages: list[ChatMessage], title: str | None = None) -> None:
    fields: dict[Any, Any] = {Chat.updated_at: utcnow()}
    if title:
        fields[Chat.title] = title
    await Chat.find_one(Chat.id == session.id).update(
        Push({Chat.messages: {"$each": [m.model_dump() for m in messages]}}),
        Set(fields),
    )


async def update(
    session: Chat,
    *,
    title: str | None = None,
    dataset_ids: list[PydanticObjectId] | None = None,
    purchase_list_ids: list[PydanticObjectId] | None = None,
) -> None:
    fields: dict[Any, Any] = {Chat.updated_at: utcnow()}
    if title is not None:
        fields[Chat.title] = title
    if dataset_ids is not None:
        fields[Chat.dataset_ids] = dataset_ids
    if purchase_list_ids is not None:
        fields[Chat.purchase_list_ids] = purchase_list_ids
    await session.update(Set(fields))


async def delete(session: Chat) -> None:
    await session.delete()
