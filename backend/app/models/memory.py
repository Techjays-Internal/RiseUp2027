"""Beanie document for long-term agent memory: durable facts about a user's business.

Shared by all agents. Conversation-level memory (each chat thread's full agent
state) lives separately in the LangGraph checkpoint collections.
"""

from datetime import datetime

from beanie import Document, PydanticObjectId
from pydantic import Field
from pymongo import DESCENDING, IndexModel

from app.schemas.memory import MemoryCategory
from app.utils.time import utcnow


class MemoryDocument(Document):
    user_id: PydanticObjectId
    content: str
    content_key: str  # normalised content, for de-duplication
    category: MemoryCategory = "fact"
    source: str = Field(description="Which agent saved it: onboarding, data_analyst, demand_planner")
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    class Settings:
        name = "agent_memories"
        indexes = [
            IndexModel([("user_id", 1), ("updated_at", DESCENDING)]),
            IndexModel([("user_id", 1), ("content_key", 1)], unique=True),
        ]
