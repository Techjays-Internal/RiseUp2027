"""Business profile reads, shared by the API and the agents."""

from __future__ import annotations

from beanie import PydanticObjectId

from app.models.business_profile import BusinessProfileDocument
from app.repositories import business_profile_repository
from app.schemas.business import BusinessProfile

_INTERNAL = {"id", "revision_id", "user_id"}


def to_schema(doc: BusinessProfileDocument) -> BusinessProfile:
    return BusinessProfile(id=str(doc.id), **doc.model_dump(exclude=_INTERNAL))


def to_agent_context(doc: BusinessProfileDocument | None) -> dict | None:
    """The profile fields an agent should see (no ids or timestamps)."""
    if doc is None:
        return None
    return doc.model_dump(exclude=_INTERNAL | {"created_at", "updated_at"}, exclude_none=True)


async def get_profile(user_id: PydanticObjectId) -> BusinessProfile | None:
    doc = await business_profile_repository.get(user_id)
    return to_schema(doc) if doc else None


async def get_agent_context(user_id: PydanticObjectId) -> dict | None:
    return to_agent_context(await business_profile_repository.get(user_id))


async def reset_profile(user_id: PydanticObjectId) -> None:
    await business_profile_repository.delete(user_id)
