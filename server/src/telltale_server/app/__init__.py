"""Telltale server process (M09): ``create_app`` builds the FastAPI app.

``uvicorn telltale_server.app:app`` and ``python -m telltale_server.app`` both work; the
module-level ``app`` is created on first access (config is read then, not at import).
"""

from __future__ import annotations

from typing import Any

from telltale_server.app.main import VERSION, create_app, main

__all__ = ["VERSION", "create_app", "main"]


def __getattr__(name: str) -> Any:
    if name == "app":
        app = create_app()
        globals()["app"] = app
        return app
    raise AttributeError(name)
