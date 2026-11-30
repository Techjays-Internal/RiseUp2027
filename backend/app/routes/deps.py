"""Shared route dependencies."""

from __future__ import annotations

from fastapi import Depends, Request

from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_token
from app.db.mongo import require_db
from app.models.user import UserDocument
from app.repositories import user_repository


async def current_user(request: Request, _: None = Depends(require_db)) -> UserDocument:
    """The signed-in user, from the session cookie. 401 if missing or invalid."""
    token = request.cookies.get(settings.cookie_name)
    user_id = decode_token(token) if token else None
    user = await user_repository.get(user_id) if user_id else None
    if user is None:
        raise UnauthorizedError("Please sign in.")
    return user
