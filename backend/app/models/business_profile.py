"""Beanie document for a user's business profile (one per user)."""

from datetime import datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import IndexModel

from app.schemas.business import BusinessProfileFields
from app.utils.time import utcnow


class BusinessProfileDocument(Document, BusinessProfileFields):
    user_id: PydanticObjectId
    onboarding_complete: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "business_profiles"
        # Partial: pre-auth profiles (no user_id) don't collide on the unique index.
        indexes = [
            IndexModel([("user_id", 1)], unique=True, partialFilterExpression={"user_id": {"$exists": True}})
        ]
