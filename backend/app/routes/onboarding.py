from fastapi import APIRouter, Depends

from app.controllers import onboarding_controller
from app.models.user import UserDocument
from app.routes.deps import current_user
from app.schemas.onboarding import OnboardingSession, OnboardingTurn, SendMessage, StartSession

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.post("/sessions", response_model=OnboardingSession)
async def start_session(
    payload: StartSession | None = None, user: UserDocument = Depends(current_user)
) -> OnboardingSession:
    """Resume the open onboarding chat, or start one. `restart: true` always starts fresh."""
    return await onboarding_controller.start(user, payload or StartSession())


@router.get("/sessions/{session_id}", response_model=OnboardingSession)
async def get_session(session_id: str, user: UserDocument = Depends(current_user)) -> OnboardingSession:
    return await onboarding_controller.get(user, session_id)


@router.post("/sessions/{session_id}/messages", response_model=OnboardingTurn)
async def send_message(
    session_id: str, payload: SendMessage, user: UserDocument = Depends(current_user)
) -> OnboardingTurn:
    """Send the owner's message; the onboarding agent replies (takes a few seconds)."""
    return await onboarding_controller.send(user, session_id, payload)
