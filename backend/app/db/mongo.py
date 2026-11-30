"""MongoDB via Beanie (async ODM on PyMongo's AsyncMongoClient)."""

from __future__ import annotations

import asyncio
import logging

from beanie import init_beanie
from pymongo import AsyncMongoClient

from app.core.config import settings
from app.core.exceptions import ServiceUnavailableError
from app.models.chat_image import ChatImageDocument
from app.models.chat_session import ChatSessionDocument
from app.models.dataset import DatasetDocument, DatasetRawDocument
from app.models.job import JobDocument
from app.models.onboarding_session import OnboardingSessionDocument
from app.models.procurement import (
    CatalogItemDocument,
    NegotiationThreadDocument,
    OrderDocument,
    ProcurementEventDocument,
    ProcurementRunDocument,
    PurchaseListDocument,
)
from app.models.business_profile import BusinessProfileDocument
from app.models.memory import MemoryDocument
from app.models.user import UserDocument

log = logging.getLogger(__name__)

DOCUMENT_MODELS = [
    UserDocument,
    BusinessProfileDocument,
    OnboardingSessionDocument,
    DatasetDocument,
    DatasetRawDocument,
    JobDocument,
    ChatSessionDocument,
    ChatImageDocument,
    MemoryDocument,
    CatalogItemDocument,
    PurchaseListDocument,
    ProcurementRunDocument,
    NegotiationThreadDocument,
    ProcurementEventDocument,
    OrderDocument,
]

_client: AsyncMongoClient | None = None
_ready = False
_init_lock = asyncio.Lock()


def get_client() -> AsyncMongoClient:
    global _client
    if _client is None:
        _client = AsyncMongoClient(settings.mongo_uri, serverSelectionTimeoutMS=3000, tz_aware=True)
    return _client


async def init_db() -> bool:
    """Initialise Beanie (registers models, creates indexes). Safe to call repeatedly."""
    global _ready
    if _ready:
        return True
    async with _init_lock:
        if _ready:
            return True
        try:
            await init_beanie(database=get_client()[settings.mongo_db], document_models=DOCUMENT_MODELS)
            _ready = True
            log.info("MongoDB ready (%s)", settings.mongo_db)
        except Exception as exc:
            log.error("MongoDB not reachable: %s", exc)
    return _ready


async def require_db() -> None:
    """FastAPI dependency: retry init if Mongo was down at startup; 503 if still down."""
    if not await init_db():
        raise ServiceUnavailableError("MongoDB is not reachable. Is `docker compose up -d` running?")


async def ping() -> bool:
    try:
        await get_client().admin.command("ping")
        return True
    except Exception:
        return False


async def close_db() -> None:
    global _client, _ready
    if _client is not None:
        await _client.close()
    _client, _ready = None, False
