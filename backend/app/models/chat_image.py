"""Beanie document for a chart image the assistant generated in a chat (PNG bytes)."""

from datetime import datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import IndexModel

from app.utils.time import utcnow


class ChatImageDocument(Document):
    user_id: PydanticObjectId
    session_id: PydanticObjectId
    png: bytes
    created_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "chat_images"
        indexes = [IndexModel([("session_id", 1)]), IndexModel([("user_id", 1)])]
