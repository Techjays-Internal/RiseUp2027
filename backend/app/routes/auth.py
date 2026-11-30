from fastapi import APIRouter, Depends, Response, status

from app.controllers import auth_controller
from app.db.mongo import require_db
from app.models.user import UserDocument
from app.routes.deps import current_user
from app.schemas.auth import AuthResult, Credentials

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/continue", response_model=AuthResult, dependencies=[Depends(require_db)])
async def continue_with_email(creds: Credentials, response: Response) -> AuthResult:
    """Sign in, or create the account if the email is new. Sets the session cookie."""
    return await auth_controller.continue_with_email(creds, response)


@router.get("/me", response_model=AuthResult)
async def me(user: UserDocument = Depends(current_user)) -> AuthResult:
    return await auth_controller.me(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    auth_controller.logout(response)
