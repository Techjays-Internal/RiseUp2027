"""The Telltale server app: ``create_app()`` (FastAPI) and ``main()`` (uvicorn).

One process (DECISIONS.md M09-Q1) serves M03's ingest routes, the REST API, the SSE stream
and, when built, the dashboard (``server.static_dir``). The lifespan builds the runtime from
``core.config`` (storage backend, queue, decision client, worker count), recovers spans left
unsensed by a previous run, then starts the sweeper, retention loop and sensor workers.
No auth in the demo: bind to ``server.host`` (127.0.0.1 by default, M09-Q3).
"""

from __future__ import annotations

import importlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any

import structlog
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.types import Scope

from telltale_core.config import Settings, load_config
from telltale_sensors.registry import Registry
from telltale_server.api.errors import install_error_handlers
from telltale_server.api.routes import create_api_router
from telltale_server.app.runtime import Runtime
from telltale_server.ingest.router import create_ingest_router

VERSION = "0.1.0"
log = structlog.get_logger(__name__)

# Extra routers from other packages: entry point group whose objects are factories
# ``(ingest) -> APIRouter`` (e.g. M11's Claude Code OTel receiver). Plus a guarded direct
# import for M11's package, which is built in parallel.
ROUTER_ENTRY_POINT = "telltale.server.routers"
KNOWN_ROUTERS = ("telltale_claude_code.otel:create_router",)
_NOT_SPA = ("api/", "ingest/", "v1/")


class SPAStaticFiles(StaticFiles):
    """The built dashboard; page URLs (no file extension, not an API path) that match no
    file get ``index.html`` so client-side routes survive a reload."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            name = path.rsplit("/", 1)[-1]
            if exc.status_code != 404 or "." in name or path.startswith(_NOT_SPA):
                raise
            return await super().get_response("index.html", scope)


def _extra_router_factories() -> list[tuple[str, Any]]:
    found: dict[str, Any] = {}
    try:
        for ep in entry_points(group=ROUTER_ENTRY_POINT):
            try:
                found[ep.value] = ep.load()
            except Exception as exc:  # a broken plugin must not stop the server
                log.warning("server.router_load_failed", entry_point=ep.value, error=str(exc))
    except Exception:  # pragma: no cover - metadata errors
        pass
    for spec in KNOWN_ROUTERS:
        if spec in found:
            continue
        module, _, attr = spec.partition(":")
        try:
            found[spec] = getattr(importlib.import_module(module), attr)
        except (ImportError, AttributeError):
            continue  # package not installed (yet)
    return list(found.items())


class _LazyIngest:
    """The ingest router is mounted before the lifespan builds the runtime; this forwards to
    the runtime's ``IngestService`` once it exists."""

    def __init__(self, app: FastAPI) -> None:
        self._app = app

    def __getattr__(self, name: str) -> Any:
        return getattr(self._app.state.rt.ingest, name)


def create_app(
    settings: Settings | None = None,
    *,
    registry: Registry | None = None,
    decide: Any = None,
    sensors_config: Any = None,
) -> FastAPI:
    """Build the app. ``registry``/``decide``/``sensors_config`` are for tests and tools;
    by default sensors come from the ``telltale.sensors`` entry points and the decision
    client from ``models.decision``."""
    settings = settings or load_config()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        rt = Runtime.build(
            settings, registry=registry, decide=decide, sensors_config=sensors_config
        )
        app.state.rt = rt
        await rt.start()
        try:
            yield
        finally:
            await rt.stop()

    app = FastAPI(
        title="Telltale server API",
        version=VERSION,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    install_error_handlers(app)
    app.include_router(create_ingest_router(_LazyIngest(app)))  # type: ignore[arg-type]
    app.include_router(create_api_router())
    ingest = _LazyIngest(app)
    for spec, factory in _extra_router_factories():
        try:
            app.include_router(factory(ingest))
            log.info("server.router_mounted", router=spec)
        except Exception as exc:
            log.warning("server.router_mount_failed", router=spec, error=str(exc))
    static = Path(settings.server.static_dir)
    if (static / "index.html").is_file():
        app.mount("/", SPAStaticFiles(directory=static, html=True), name="dashboard")
    return app


def main(settings: Settings | None = None) -> None:
    import uvicorn

    settings = settings or load_config()
    uvicorn.run(
        create_app(settings),
        host=settings.server.host,
        port=settings.server.port,
        log_level="info",
        timeout_graceful_shutdown=5,
    )
