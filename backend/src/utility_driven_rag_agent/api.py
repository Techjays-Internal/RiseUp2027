"""HTTP API. Composition root for everything that serves requests.

Mount the router of every context in `build_app`, and build its real
adapters in `create_app`.
"""

from collections.abc import AsyncIterator, Callable
import contextlib

import fastapi
import fastapi.responses
import fastapi.routing
import uvicorn

from utility_driven_rag_agent.runtime import observability
from utility_driven_rag_agent.runtime import settings
from utility_driven_rag_agent.runtime import temporal_client
from utility_driven_rag_agent.shared import errors
from utility_driven_rag_agent.system.application import ping_service
from utility_driven_rag_agent.system.infrastructure.temporal import runner
from utility_driven_rag_agent.system.interface import router as system_router

_Lifespan = Callable[
    [fastapi.FastAPI], contextlib.AbstractAsyncContextManager[None]
]


def build_app(
    *,
    ping_runner: ping_service.PingRunner,
    lifespan: _Lifespan | None = None,
) -> fastapi.FastAPI:
    """Wires use cases to routes.

    Does no I/O, so tests call it with fakes.

    Args:
        ping_runner: The adapter that runs pings.
        lifespan: Startup and shutdown work, such as connecting clients.

    Returns:
        The app, with every route under `/api`.
    """
    app = fastapi.FastAPI(
        title="Utility-Driven RAG Agent",
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
    )
    app.add_exception_handler(errors.NotFoundError, _not_found)
    app.include_router(
        system_router.build_router(ping_service.PingService(ping_runner)),
        prefix="/api",
    )
    return app


def create_app() -> fastapi.FastAPI:
    """Builds the app with its real adapters. Run by `uvicorn --factory`.

    Nothing connects here: Temporal is reached when the server starts. That
    keeps this safe to call for exporting the OpenAPI schema.
    """
    config = settings.load()
    observability.configure("utility-driven-rag-agent-api")
    temporal = temporal_client.ClientHolder(config)

    @contextlib.asynccontextmanager
    async def lifespan(_: fastapi.FastAPI) -> AsyncIterator[None]:
        await temporal.connect()
        yield

    app = build_app(
        ping_runner=runner.TemporalPingRunner(
            temporal.get, config.temporal_task_queue
        ),
        lifespan=lifespan,
    )
    observability.instrument_api(app)
    return app


def main() -> None:
    """Entry point of the `api` command."""
    config = settings.load()
    uvicorn.run(
        "utility_driven_rag_agent.api:create_app",
        factory=True,
        host=config.api_host,
        port=config.api_port,
    )


def _operation_id(route: fastapi.routing.APIRoute) -> str:
    # The generated frontend client names its functions after operation ids,
    # so keep them short: the route function's name. Names must therefore be
    # unique across all contexts.
    return route.name


async def _not_found(
    _: fastapi.Request, error: Exception
) -> fastapi.responses.JSONResponse:
    return fastapi.responses.JSONResponse(
        status_code=fastapi.status.HTTP_404_NOT_FOUND,
        content={"detail": str(error)},
    )
