"""Email + password auth. One endpoint signs in existing users and creates new ones."""

from __future__ import annotations

from app.core.exceptions import UnauthorizedError
from app.core.security import create_token, hash_password, verify_password
from app.models.user import UserDocument
from app.repositories import business_profile_repository, user_repository
from app.schemas.auth import AuthResult, Credentials, UserOut


def to_user_out(user: UserDocument) -> UserOut:
    return UserOut(id=str(user.id), email=user.email, created_at=user.created_at)


async def _onboarding_complete(user: UserDocument) -> bool:
    profile = await business_profile_repository.get(user.id)
    return bool(profile and profile.onboarding_complete)


async def continue_with_email(creds: Credentials) -> tuple[AuthResult, str]:
    """Sign in, or create the account if the email is new. Returns (result, session token)."""
    user = await user_repository.get_by_email(creds.email)
    is_new = user is None
    if is_new:
        user = await user_repository.create(creds.email, hash_password(creds.password))
    else:
        if not verify_password(creds.password, user.password_hash):
            raise UnauthorizedError("Incorrect password for this email.")
        await user_repository.touch_login(user)

    result = AuthResult(
        user=to_user_out(user),
        is_new=is_new,
        onboarding_complete=False if is_new else await _onboarding_complete(user),
    )
    return result, create_token(str(user.id))


async def me(user: UserDocument) -> AuthResult:
    return AuthResult(user=to_user_out(user), is_new=False, onboarding_complete=await _onboarding_complete(user))
