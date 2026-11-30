from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.chat import ChatMessage, SendMessage
from app.schemas.business import BusinessProfile

__all__ = ["ChatMessage", "SendMessage", "OnboardingSession", "StartSession", "OnboardingTurn"]


class OnboardingSession(BaseModel):
    id: str
    complete: bool
    created_at: datetime
    messages: list[ChatMessage]
    profile: BusinessProfile | None = None


class StartSession(BaseModel):
    restart: bool = Field(False, description="Start a new conversation even if one is open (e.g. to edit the profile)")


class OnboardingTurn(BaseModel):
    session_id: str
    reply: ChatMessage
    complete: bool
    profile: BusinessProfile | None = None
