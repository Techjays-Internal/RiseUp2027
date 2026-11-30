"""Beanie document for a chat session with the assistant (ChatGPT-style).

Sessions belong to a user, not to a file: any uploaded files can be attached as
context (`dataset_ids`) and changed at any time. Each session is also its own
LangGraph thread (conversation memory).
"""

from datetime import datetime

from beanie import Document, PydanticObjectId
from pydantic import BaseModel, Field
from pymongo import DESCENDING, IndexModel

from app.schemas.chat import ChatMessage
from app.utils.time import utcnow


class ChatSessionDocument(Document):
    user_id: PydanticObjectId
    title: str | None = None  # set from the first question; owner can rename
    dataset_ids: list[PydanticObjectId] = []  # attached sales files
    purchase_list_ids: list[PydanticObjectId] = []  # attached purchase lists (procurement)
    messages: list[ChatMessage] = []
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "chat_sessions_v2"
        indexes = [IndexModel([("user_id", 1), ("updated_at", DESCENDING)])]


class ChatSessionListView(BaseModel):
    """Projection for the session sidebar: no message bodies."""

    id: PydanticObjectId = Field(alias="_id")
    title: str | None = None
    dataset_ids: list[PydanticObjectId] = []
    purchase_list_ids: list[PydanticObjectId] = []
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    class Settings:
        projection = {
            "_id": 1,
            "title": 1,
            "dataset_ids": 1,
            "purchase_list_ids": 1,
            "created_at": 1,
            "updated_at": 1,
            "message_count": {"$size": "$messages"},
        }
