from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

MemoryCategory = Literal["preference", "fact", "pattern", "event", "feedback"]


class MemoryCreate(BaseModel):
    """What an agent passes to `remember`."""

    content: str = Field(
        min_length=3,
        max_length=300,
        description="One durable fact in a short sentence, e.g. 'Saturdays are busy because of the weekly market'",
    )
    category: MemoryCategory = Field(
        "fact",
        description="preference = how the owner likes things done; fact = about the business; "
        "pattern = recurring demand pattern; event = upcoming or recurring event; feedback = owner's reaction to advice",
    )


class Memory(BaseModel):
    id: str
    content: str
    category: MemoryCategory
    source: str
    created_at: datetime
    updated_at: datetime
