"""Qdrant client for RAG.

Only the connection and health check for now. What gets indexed (business notes,
supplier info, past recommendations, ...) is still to be decided.
"""

from __future__ import annotations

from functools import lru_cache

from qdrant_client import QdrantClient

from app.core.config import settings


@lru_cache(maxsize=1)
def get_client() -> QdrantClient:
    return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key, timeout=3)


def ping() -> bool:
    try:
        get_client().get_collections()
        return True
    except Exception:
        return False
