"""Beanie document for an onboarding conversation."""

from datetime import datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import DESCENDING, IndexModel

from app.schemas.chat import ChatMessage
from app.utils.time import utcnow


class OnboardingSessionDocument(Document):
    user_id: PydanticObjectId
    complete: bool = False
    created_at: datetime = Field(default_factory=utcnow)
    messages: list[ChatMessage] = []

    class Settings:
        name = "onboarding_sessions"
        indexes = [IndexModel([("user_id", 1), ("complete", 1), ("created_at", DESCENDING)])]
