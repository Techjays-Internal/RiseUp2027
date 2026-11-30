"""Data access for user accounts (Beanie)."""

from __future__ import annotations

from beanie.operators import Set

from app.models.user import UserDocument
from app.utils.ids import parse_id
from app.utils.time import utcnow


async def get_by_email(email: str) -> UserDocument | None:
    return await UserDocument.find_one(UserDocument.email == email.lower())


async def get(user_id: str) -> UserDocument | None:
    oid = parse_id(user_id)
    return None if oid is None else await UserDocument.get(oid)


async def create(email: str, password_hash: str) -> UserDocument:
    return await UserDocument(email=email.lower(), password_hash=password_hash, last_login_at=utcnow()).insert()


async def touch_login(user: UserDocument) -> None:
    await user.update(Set({UserDocument.last_login_at: utcnow()}))
