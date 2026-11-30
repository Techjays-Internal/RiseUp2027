"""HTTP routes of the system context."""

import fastapi

from utility_driven_rag_agent.system.application import ping_service
from utility_driven_rag_agent.system.interface import schemas


def build_router(service: ping_service.PingService) -> fastapi.APIRouter:
    """Builds the routes around the use cases they call.

    A factory instead of a FastAPI `Depends` provider: the provider would
    have to be imported from `api.py`, and this layer must not know who
    wires it.

    Args:
        service: The ping use cases, already wired to their adapters.

    Returns:
        A router to mount under `/api`.
    """
    router = fastapi.APIRouter(prefix="/system", tags=["system"])

    @router.post("/pings", status_code=fastapi.status.HTTP_202_ACCEPTED)
    async def start_ping(
        body: schemas.StartPingRequest,
    ) -> schemas.PingStarted:
        """Starts a ping and returns its id without waiting for the answer."""
        ping_id = await service.start_ping(body.message)
        return schemas.PingStarted(id=ping_id)

    @router.get(
        "/pings/{ping_id}",
        responses={
            fastapi.status.HTTP_404_NOT_FOUND: {
                "description": "No ping has this id."
            }
        },
    )
    async def get_ping(ping_id: str) -> schemas.PingView:
        """Returns the status of a ping, and its reply once it completed."""
        return schemas.PingView.from_domain(await service.get_ping(ping_id))

    return router
