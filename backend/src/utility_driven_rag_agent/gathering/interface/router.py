"""HTTP routes of the comparison page."""

import fastapi

from utility_driven_rag_agent.gathering.application import comparison_service
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.interface import schemas


def build_router(
    service: comparison_service.ComparisonService,
) -> fastapi.APIRouter:
    """Builds the routes around the use cases they call.

    Args:
        service: The comparison use cases, already wired to their adapters.

    Returns:
        A router to mount under `/api`.
    """
    router = fastapi.APIRouter(prefix="/gathering", tags=["gathering"])

    @router.get("/cases")
    async def list_cases() -> list[comparison_service.CaseSummary]:
        """Lists the golden cases a comparison can run."""
        return service.list_cases()

    @router.post(
        "/comparisons",
        status_code=fastapi.status.HTTP_202_ACCEPTED,
        responses={
            fastapi.status.HTTP_404_NOT_FOUND: {
                "description": "No golden case has this id."
            }
        },
    )
    async def start_comparison(
        body: schemas.StartComparisonRequest,
    ) -> schemas.ComparisonStarted:
        """Starts both agents on one trigger and returns without waiting."""
        return schemas.ComparisonStarted(
            id=await service.start(body.to_domain())
        )

    @router.get(
        "/comparisons/{comparison_id}",
        responses={
            fastapi.status.HTTP_404_NOT_FOUND: {
                "description": "No comparison has this id."
            }
        },
    )
    async def get_comparison(
        comparison_id: str,
        cursor: int = fastapi.Query(
            default=0,
            ge=0,
            description="Return only events from this position on.",
        ),
    ) -> comparison_service.Comparison:
        """Returns where a comparison is, and its events after a cursor."""
        return await service.fetch(comparison_id, cursor)

    @router.get(
        "/messages/{message_id}",
        responses={
            fastapi.status.HTTP_404_NOT_FOUND: {
                "description": "No message has this id."
            }
        },
    )
    async def get_message(message_id: str) -> mail.Message:
        """Returns one message of the mailbox, to read beside a brief."""
        return service.message(message_id)

    return router
