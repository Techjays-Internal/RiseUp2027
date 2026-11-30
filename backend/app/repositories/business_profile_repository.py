"""Data access for business profiles (Beanie). One profile per user."""

from __future__ import annotations

from typing import Any

from beanie import PydanticObjectId
from beanie.operators import Set

from app.models.business_profile import BusinessProfileDocument
from app.utils.time import utcnow


async def get(user_id: PydanticObjectId) -> BusinessProfileDocument | None:
    return await BusinessProfileDocument.find_one(BusinessProfileDocument.user_id == user_id)


async def upsert_fields(user_id: PydanticObjectId, fields: dict[str, Any]) -> BusinessProfileDocument:
    """Set the given fields on the user's profile, creating it if needed."""
    profile = await get(user_id)
    if profile is None:
        return await BusinessProfileDocument(user_id=user_id, **fields).insert()
    await profile.update(Set({**fields, "updated_at": utcnow()}))
    return await BusinessProfileDocument.get(profile.id)


async def delete(user_id: PydanticObjectId) -> None:
    await BusinessProfileDocument.find(BusinessProfileDocument.user_id == user_id).delete()
