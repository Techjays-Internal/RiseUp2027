"""Data access for onboarding conversations (Beanie). Scoped to the owner."""

from __future__ import annotations

from beanie import PydanticObjectId
from beanie.operators import Push, Set

from app.models.onboarding_session import OnboardingSessionDocument as Session
from app.schemas.chat import ChatMessage
from app.utils.ids import parse_id


async def create(user_id: PydanticObjectId, first_message: ChatMessage) -> Session:
    return await Session(user_id=user_id, messages=[first_message]).insert()


async def get(user_id: PydanticObjectId, session_id: str) -> Session | None:
    oid = parse_id(session_id)
    if oid is None:
        return None
    return await Session.find_one(Session.id == oid, Session.user_id == user_id)


async def get_latest_open(user_id: PydanticObjectId) -> Session | None:
    return (
        await Session.find(Session.user_id == user_id, Session.complete == False)  # noqa: E712 (Mongo query)
        .sort(-Session.created_at)
        .first_or_none()
    )


async def close_all_open(user_id: PydanticObjectId) -> None:
    await Session.find(Session.user_id == user_id, Session.complete == False).update_many(  # noqa: E712
        Set({Session.complete: True})
    )


async def append_messages(session_id: PydanticObjectId, messages: list[ChatMessage], complete: bool) -> None:
    await Session.find_one(Session.id == session_id).update(
        Push({Session.messages: {"$each": [m.model_dump() for m in messages]}}),
        Set({Session.complete: complete}),
    )
