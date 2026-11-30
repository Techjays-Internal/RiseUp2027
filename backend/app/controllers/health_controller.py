import asyncio

from app.core.config import settings
from app.db import mongo, qdrant
from app.schemas.health import Health
from app.services import forecast_service, llm_service, sandbox_service


async def _timesfm() -> str:
    return await forecast_service.timesfm_status() if settings.forecaster == "timesfm" else "disabled"


async def get_health() -> Health:
    mongo_ok, qdrant_ok, llm_ok, timesfm, sandbox = await asyncio.gather(
        mongo.ping(),
        asyncio.to_thread(qdrant.ping),  # qdrant-client's sync client
        llm_service.ping(),
        _timesfm(),
        sandbox_service.status(),
    )
    return Health(
        mongo=mongo_ok,
        qdrant=qdrant_ok,
        llm=llm_ok,
        llm_model=settings.llm_model,
        forecaster=settings.forecaster,
        timesfm=timesfm,
        sandbox=sandbox,
    )
