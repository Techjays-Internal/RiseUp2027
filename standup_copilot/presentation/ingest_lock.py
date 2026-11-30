"""Single-run lock for ingest: the CLI (launchd) and the UI never run at once.

An exclusive, non-blocking ``fcntl.flock`` on ``<ledger dir>/ingest.lock``.
The OS drops the lock if the process dies, so a crash never leaves it stuck.
"""
import fcntl
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def ingest_lock(path: Path) -> Iterator[bool]:
    """Yields True while holding the lock, False (immediately) if another holds it."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
