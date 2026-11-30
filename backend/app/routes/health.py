from fastapi import APIRouter

from app.controllers import health_controller
from app.schemas.health import Health

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=Health)
async def health() -> Health:
    return await health_controller.get_health()
