"""Chat memory that survives an app restart (Week 2, Wednesday: "persist state across
turns or sessions").

- The conversation itself (every message, plus a paused Confirm card) is saved by
  LangGraph's SqliteSaver in data/checkpoints.db, keyed by thread_id.
- The chat_threads table remembers which thread is each user's *current* chat, so
  after a restart the chat page reopens the same conversation.

Evals and tests keep using the in-memory checkpointer (fresh state every run).
"""
import sqlite3
import uuid
from functools import lru_cache
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy import select

from app.config import get_settings
from app.db.models import ChatThread


@lru_cache
def get_checkpointer() -> SqliteSaver:
    path = Path(get_settings().checkpoint_db)
    path.parent.mkdir(parents=True, exist_ok=True)
    # One connection shared by Streamlit's threads; SqliteSaver locks around it.
    conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
    saver = SqliteSaver(conn)
    saver.setup()
    return saver


def current_thread(s, user_id: int) -> str:
    """The user's latest chat, or a new one if they never chatted."""
    row = s.scalars(select(ChatThread).where(ChatThread.user_id == user_id)
                    .order_by(ChatThread.id.desc()).limit(1)).first()
    return row.thread_id if row else new_thread(s, user_id)


def new_thread(s, user_id: int) -> str:
    thread_id = uuid.uuid4().hex
    s.add(ChatThread(user_id=user_id, thread_id=thread_id))
    s.flush()
    return thread_id
