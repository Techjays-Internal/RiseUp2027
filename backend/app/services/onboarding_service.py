"""Onboarding conversations: start/resume a session and run one agent turn per message."""

from __future__ import annotations

import logging

from beanie import PydanticObjectId

from app.agents.onboarding import agent as onboarding_agent
from app.agents.onboarding.prompts import EDIT_GREETING, GREETING
from app.core.exceptions import InvalidInputError, NotFoundError
from app.models.onboarding_session import OnboardingSessionDocument
from app.repositories import business_profile_repository, onboarding_repository
from app.schemas.chat import ChatMessage
from app.schemas.onboarding import OnboardingSession, OnboardingTurn
from app.services import business_service
from app.utils.time import utcnow

log = logging.getLogger(__name__)


async def _to_schema(doc: OnboardingSessionDocument) -> OnboardingSession:
    return OnboardingSession(
        id=str(doc.id),
        complete=doc.complete,
        created_at=doc.created_at,
        messages=doc.messages,
        profile=await business_service.get_profile(doc.user_id),
    )


async def start_session(user_id: PydanticObjectId, restart: bool = False) -> OnboardingSession:
    """Resume the open conversation, or start a new one (always new when `restart`)."""
    if not restart and (open_session := await onboarding_repository.get_latest_open(user_id)):
        return await _to_schema(open_session)

    await onboarding_repository.close_all_open(user_id)
    profile = await business_profile_repository.get(user_id)
    if profile and profile.owner_name:
        text = EDIT_GREETING.format(name=profile.owner_name.split()[0])
    else:
        text = GREETING
    doc = await onboarding_repository.create(user_id, ChatMessage(role="assistant", content=text, at=utcnow()))
    return await _to_schema(doc)


async def get_session(user_id: PydanticObjectId, session_id: str) -> OnboardingSession:
    doc = await onboarding_repository.get(user_id, session_id)
    if doc is None:
        raise NotFoundError("Onboarding session not found.")
    return await _to_schema(doc)


async def send_message(user_id: PydanticObjectId, session_id: str, content: str) -> OnboardingTurn:
    session = await onboarding_repository.get(user_id, session_id)
    if session is None:
        raise NotFoundError("Onboarding session not found.")
    if session.complete:
        raise InvalidInputError("This conversation is finished. Start a new one to edit your profile.")

    user_msg = ChatMessage(role="user", content=content.strip(), at=utcnow())
    result = await onboarding_agent.run_turn(user_id, str(session.id), session.messages, user_msg.content)
    if result.saved_fields:
        log.info("Onboarding saved: %s", ", ".join(result.saved_fields))

    reply = ChatMessage(role="assistant", content=result.reply, at=utcnow(), tools_used=result.tools_used)
    await onboarding_repository.append_messages(session.id, [user_msg, reply], complete=result.completed)
    return OnboardingTurn(
        session_id=session_id,
        reply=reply,
        complete=result.completed,
        profile=await business_service.get_profile(user_id),
    )
