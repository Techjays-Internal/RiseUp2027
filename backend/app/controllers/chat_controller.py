from app.models.user import UserDocument
from app.schemas.chat import (
    ChatSessionDetail,
    ChatSessionSummary,
    CreateSession,
    DataChatReply,
    SendMessage,
    UpdateSession,
)
from app.services import chat_service


async def list_all(user: UserDocument) -> list[ChatSessionSummary]:
    return await chat_service.list_sessions(user.id)


async def create(user: UserDocument, payload: CreateSession) -> ChatSessionDetail:
    return await chat_service.create_session(user.id, payload.dataset_ids, payload.purchase_list_ids)


async def get(user: UserDocument, session_id: str) -> ChatSessionDetail:
    return await chat_service.get_session(user.id, session_id)


async def update(user: UserDocument, session_id: str, payload: UpdateSession) -> ChatSessionDetail:
    return await chat_service.update_session(
        user.id, session_id, payload.title, payload.dataset_ids, payload.purchase_list_ids
    )


async def delete(user: UserDocument, session_id: str) -> None:
    await chat_service.delete_session(user.id, session_id)


async def ask(user: UserDocument, session_id: str, payload: SendMessage) -> DataChatReply:
    return await chat_service.ask(user.id, session_id, payload.content)


def starter_suggestions() -> list[str]:
    return chat_service.suggestions_for_new_chat()


async def image(user: UserDocument, image_id: str) -> bytes:
    return await chat_service.get_image(user.id, image_id)
