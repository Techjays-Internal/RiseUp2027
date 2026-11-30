from fastapi import APIRouter, Depends, status

from app.controllers import business_controller
from app.models.user import UserDocument
from app.routes.deps import current_user
from app.schemas.business import BusinessProfile

router = APIRouter(prefix="/business", tags=["business"])


@router.get("/profile", response_model=BusinessProfile | None)
async def get_profile(user: UserDocument = Depends(current_user)) -> BusinessProfile | None:
    """The signed-in user's business profile, or null before onboarding."""
    return await business_controller.get_profile(user)


@router.delete("/profile", status_code=status.HTTP_204_NO_CONTENT)
async def reset_profile(user: UserDocument = Depends(current_user)) -> None:
    """Delete the profile so onboarding starts from scratch."""
    await business_controller.reset_profile(user)
