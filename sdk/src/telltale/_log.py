"""SDK logging: structlog over the stdlib ``telltale`` logger.

The SDK is a library inside someone else's process, so it never configures logging
globally. Records go to ``logging.getLogger("telltale")``; the host decides where they
end up (by default only warnings and errors reach stderr). No secrets are ever logged.
"""

from __future__ import annotations

import contextlib
import logging
import threading
from typing import Any

import structlog

_stdlib = logging.getLogger("telltale")
log = structlog.wrap_logger(
    _stdlib,
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.KeyValueRenderer(key_order=["event"], drop_missing=True),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
)

_seen: set[str] = set()
_seen_lock = threading.Lock()


def log_once(level: str, key: str, event: str, **kw: Any) -> None:
    """Log ``event`` at ``level`` the first time ``key`` is seen; later calls are silent."""
    with _seen_lock:
        if key in _seen:
            return
        _seen.add(key)
    with contextlib.suppress(Exception):  # logging must never break the host
        getattr(log, level)(event, **kw)


def reset_once() -> None:
    with _seen_lock:
        _seen.clear()
