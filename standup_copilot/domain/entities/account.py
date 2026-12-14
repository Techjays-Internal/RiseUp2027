"""A connected Gmail account (identified by a hashed key, never by email in storage)."""
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


class Account(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    email: str
    status: Literal["ok", "needs_sign_in"] = "ok"
    last_error: str = ""
    last_fetched: datetime | None = None

    @field_validator("last_fetched")
    @classmethod
    def _aware(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return None
        if v.tzinfo is None or v.utcoffset() is None:
            raise ValueError("last_fetched must be timezone-aware")
        return v.astimezone(timezone.utc)
