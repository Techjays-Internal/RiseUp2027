"""Tools for the onboarding agent: save what was learned, and finish onboarding."""

from __future__ import annotations

import json

from beanie import PydanticObjectId
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

from app.repositories import business_profile_repository
from app.schemas.business import REQUIRED_PROFILE_FIELDS, BusinessProfileFields


class OnboardingContext:
    """Per-turn state shared by the tools. Bound to one user."""

    def __init__(self, user_id: PydanticObjectId) -> None:
        self.user_id = user_id
        self.completed = False
        self.saved_fields: set[str] = set()


class _NoArgs(BaseModel):
    pass


def build_tools(ctx: OnboardingContext) -> list[BaseTool]:
    async def save_profile(**kwargs) -> str:
        # args_schema validation already ran; drop fields the model didn't send.
        update = BusinessProfileFields.model_validate(kwargs).model_dump(exclude_none=True)
        if not update:
            return json.dumps({"saved": [], "note": "Nothing to save - pass at least one field."})
        profile = await business_profile_repository.upsert_fields(ctx.user_id, update)
        ctx.saved_fields.update(update)
        missing = [f for f in REQUIRED_PROFILE_FIELDS if not getattr(profile, f)]
        return json.dumps({"saved": sorted(update), "still_required": missing})

    async def complete_onboarding() -> str:
        profile = await business_profile_repository.get(ctx.user_id)
        missing = [f for f in REQUIRED_PROFILE_FIELDS if profile is None or not getattr(profile, f)]
        if missing:
            return json.dumps({"completed": False, "missing_required": missing})
        await business_profile_repository.upsert_fields(ctx.user_id, {"onboarding_complete": True})
        ctx.completed = True
        return json.dumps({"completed": True})

    return [
        StructuredTool.from_function(
            coroutine=save_profile,
            name="save_profile",
            description="Save facts learned about the owner and business. Pass only the fields you learned.",
            args_schema=BusinessProfileFields,
        ),
        StructuredTool.from_function(
            coroutine=complete_onboarding,
            name="complete_onboarding",
            description="Mark onboarding as finished. Fails if owner_name, business_name or business_type is missing.",
            args_schema=_NoArgs,
        ),
    ]
