from fastapi import Response

from app.core.config import settings
from app.models.user import UserDocument
from app.schemas.auth import AuthResult, Credentials
from app.services import auth_service


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        max_age=settings.jwt_expire_hours * 3600,
        httponly=True,  # not readable from JavaScript
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


async def continue_with_email(creds: Credentials, response: Response) -> AuthResult:
    result, token = await auth_service.continue_with_email(creds)
    _set_session_cookie(response, token)
    return result


async def me(user: UserDocument) -> AuthResult:
    return await auth_service.me(user)


def logout(response: Response) -> None:
    response.delete_cookie(settings.cookie_name, path="/")
