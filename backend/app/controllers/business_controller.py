from app.models.user import UserDocument
from app.schemas.business import BusinessProfile
from app.services import business_service


async def get_profile(user: UserDocument) -> BusinessProfile | None:
    return await business_service.get_profile(user.id)


async def reset_profile(user: UserDocument) -> None:
    await business_service.reset_profile(user.id)
