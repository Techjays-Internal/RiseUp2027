"""Conversation memory: LangGraph checkpoints in a local SQLite file, keyed by thread id.

Each turn of a conversation is saved under its thread id, so a follow-up question
("and how many are on Plus?") sees the earlier questions, answers and SQL. The file
holds query results from the dev database, so it stays local and is gitignored.
"""

import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

MEMORY_PATH = Path(__file__).resolve().parents[2] / ".pepsight" / "memory.sqlite"


def memory_path() -> Path:
    return Path(os.getenv("PEPSIGHT_MEMORY_PATH") or MEMORY_PATH)


def new_thread_id() -> str:
    return uuid.uuid4().hex[:12]


@contextmanager
def open_memory(path: Path | None = None) -> Iterator[SqliteSaver]:
    path = path or memory_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    try:
        yield SqliteSaver(conn)
    finally:
        conn.close()
