"""Beanie document for user accounts."""

from datetime import datetime

from beanie import Document, Indexed
from pydantic import Field

from app.utils.time import utcnow


class UserDocument(Document):
    email: Indexed(str, unique=True)  # stored lower-cased
    password_hash: str
    created_at: datetime = Field(default_factory=utcnow)
    last_login_at: datetime | None = None

    class Settings:
        name = "users"
