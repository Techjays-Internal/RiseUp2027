from app.models.user import UserDocument
from app.schemas.onboarding import OnboardingSession, OnboardingTurn, SendMessage, StartSession
from app.services import onboarding_service


async def start(user: UserDocument, payload: StartSession) -> OnboardingSession:
    return await onboarding_service.start_session(user.id, payload.restart)


async def get(user: UserDocument, session_id: str) -> OnboardingSession:
    return await onboarding_service.get_session(user.id, session_id)


async def send(user: UserDocument, session_id: str, payload: SendMessage) -> OnboardingTurn:
    return await onboarding_service.send_message(user.id, session_id, payload.content)
