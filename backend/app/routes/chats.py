from fastapi import APIRouter, Depends, Response, status

from app.controllers import chat_controller
from app.models.user import UserDocument
from app.routes.deps import current_user
from app.schemas.chat import (
    ChatSessionDetail,
    ChatSessionSummary,
    CreateSession,
    DataChatReply,
    SendMessage,
    UpdateSession,
)

router = APIRouter(prefix="/chats", tags=["chat"])


@router.get("", response_model=list[ChatSessionSummary])
async def list_chats(user: UserDocument = Depends(current_user)) -> list[ChatSessionSummary]:
    """The user's chat sessions, newest first."""
    return await chat_controller.list_all(user)


@router.get("/suggestions", response_model=list[str])
async def starter_suggestions(_: UserDocument = Depends(current_user)) -> list[str]:
    """Starter questions for a new chat with no files attached."""
    return chat_controller.starter_suggestions()


@router.get("/images/{image_id}", response_class=Response, responses={200: {"content": {"image/png": {}}}})
async def chat_image(image_id: str, user: UserDocument = Depends(current_user)) -> Response:
    """A chart the assistant drew in one of the user's chats (PNG)."""
    png = await chat_controller.image(user, image_id)
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@router.post("", response_model=ChatSessionDetail, status_code=status.HTTP_201_CREATED)
async def create_chat(payload: CreateSession, user: UserDocument = Depends(current_user)) -> ChatSessionDetail:
    """Start a chat, optionally with files attached."""
    return await chat_controller.create(user, payload)


@router.get("/{session_id}", response_model=ChatSessionDetail)
async def get_chat(session_id: str, user: UserDocument = Depends(current_user)) -> ChatSessionDetail:
    return await chat_controller.get(user, session_id)


@router.patch("/{session_id}", response_model=ChatSessionDetail)
async def update_chat(
    session_id: str, payload: UpdateSession, user: UserDocument = Depends(current_user)
) -> ChatSessionDetail:
    """Rename the chat and/or replace its attached files."""
    return await chat_controller.update(user, session_id, payload)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat(session_id: str, user: UserDocument = Depends(current_user)) -> None:
    """Delete the chat and its conversation memory (long-term memories are kept)."""
    await chat_controller.delete(user, session_id)


@router.post("/{session_id}/messages", response_model=DataChatReply)
async def ask(session_id: str, payload: SendMessage, user: UserDocument = Depends(current_user)) -> DataChatReply:
    """Send a message to the assistant in this chat (takes a few seconds)."""
    return await chat_controller.ask(user, session_id, payload)
