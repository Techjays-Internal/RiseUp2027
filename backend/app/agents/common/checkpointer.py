"""Conversation memory: LangGraph checkpoints stored in MongoDB.

Every agent conversation is a LangGraph *thread*. After each step the full agent
state (messages, tool calls, tool results) is saved to the `agent_checkpoints`
collections, so a conversation resumes exactly where it left off - across
requests and server restarts.

The saver uses PyMongo's sync client; its async methods run in a thread pool.
"""

from __future__ import annotations

import logging
from functools import lru_cache

from langgraph.checkpoint.mongodb import MongoDBSaver
from pymongo import MongoClient

from app.core.config import settings

log = logging.getLogger(__name__)

CHECKPOINTS = "agent_checkpoints"
CHECKPOINT_WRITES = "agent_checkpoint_writes"


@lru_cache(maxsize=1)
def _client() -> MongoClient:
    return MongoClient(settings.mongo_uri, serverSelectionTimeoutMS=3000, tz_aware=True)


@lru_cache(maxsize=1)
def get_checkpointer() -> MongoDBSaver:
    return MongoDBSaver(
        _client(),
        db_name=settings.mongo_db,
        checkpoint_collection_name=CHECKPOINTS,
        writes_collection_name=CHECKPOINT_WRITES,
    )


def thread_config(thread_id: str, recursion_limit: int) -> dict:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": recursion_limit}


async def has_thread(thread_id: str) -> bool:
    return await get_checkpointer().aget_tuple({"configurable": {"thread_id": thread_id}}) is not None


async def delete_thread(thread_id: str) -> None:
    await get_checkpointer().adelete_thread(thread_id)


def close() -> None:
    if _client.cache_info().currsize:
        _client().close()
        _client.cache_clear()
        get_checkpointer.cache_clear()


# Thread ids - one place, so every agent names its threads consistently.
def onboarding_thread(session_id: str) -> str:
    return f"onboarding:{session_id}"


def data_chat_thread(session_id: str) -> str:
    return f"data_chat:{session_id}"


def plan_thread(job_id: str) -> str:
    return f"plan:{job_id}"


def cleaning_thread(dataset_id: str) -> str:
    return f"clean:{dataset_id}"
