"""Chat with the assistant: ChatGPT-style sessions; uploaded files attach as context.

Each session keeps its own messages (for the UI) and its own LangGraph thread
(conversation memory). Long-term memories are shared across all sessions.
"""

from __future__ import annotations

from beanie import PydanticObjectId

from app.agents.common.checkpointer import data_chat_thread, delete_thread
from app.agents.data_analyst import agent as analyst
from app.agents.data_analyst.prompts import suggestions
from app.agents.data_analyst.tools import AnalystContext, AnalystFile
from app.core.exceptions import InvalidInputError, NotFoundError
from app.models.chat_session import ChatSessionDocument, ChatSessionListView
from app.models.dataset import DatasetMeta
from app.repositories import chat_image_repository, chat_repository, dataset_repository, job_repository
from app.services import marketplace_service
from app.schemas.chat import (
    AttachedFile,
    ChatMessage,
    ChatSessionDetail,
    ChatSessionSummary,
    DataChatReply,
)
from app.utils import tabular
from app.utils.ids import parse_id
from app.utils.time import utcnow

NEW_CHAT_TITLE = "New chat"
TITLE_MAX = 60


def _title_from(question: str) -> str:
    text = " ".join(question.split())
    return text if len(text) <= TITLE_MAX else text[: TITLE_MAX - 1].rsplit(" ", 1)[0] + "…"


def _summary(view: ChatSessionListView | ChatSessionDocument, count: int | None = None) -> ChatSessionSummary:
    return ChatSessionSummary(
        id=str(view.id),
        title=view.title or NEW_CHAT_TITLE,
        dataset_ids=[str(d) for d in view.dataset_ids],
        purchase_list_ids=[str(p) for p in getattr(view, 'purchase_list_ids', [])],
        created_at=view.created_at,
        updated_at=view.updated_at,
        message_count=count if count is not None else getattr(view, "message_count", 0),
    )


def _attached(meta: DatasetMeta) -> AttachedFile:
    return AttachedFile(
        id=str(meta.id),
        filename=meta.filename,
        start_date=meta.profile.start_date,
        end_date=meta.profile.end_date,
        item_count=meta.profile.item_count,
    )


def _display_names(metas: list[DatasetMeta]) -> list[str]:
    """Unique names the agent uses for files (same filename uploaded twice -> 'sales.csv (2)')."""
    seen: dict[str, int] = {}
    names = []
    for m in metas:
        seen[m.filename] = seen.get(m.filename, 0) + 1
        names.append(m.filename if seen[m.filename] == 1 else f"{m.filename} ({seen[m.filename]})")
    return names


async def _validate_files(user_id: PydanticObjectId, dataset_ids: list[str]) -> list[PydanticObjectId]:
    oids = list(dict.fromkeys(parse_id(d) for d in dataset_ids))
    if None in oids:
        raise InvalidInputError("Invalid file id.")
    metas = await dataset_repository.get_metas(user_id, oids)
    if len(metas) != len(oids):
        raise NotFoundError("One of the attached files was not found or is still being cleaned.")
    return oids


async def _session(user_id: PydanticObjectId, session_id: str) -> ChatSessionDocument:
    session = await chat_repository.get(user_id, session_id)
    if session is None:
        raise NotFoundError("Chat not found.")
    return session


async def _validate_lists(user_id: PydanticObjectId, list_ids: list[str]) -> list[PydanticObjectId]:
    oids = list(dict.fromkeys(parse_id(i) for i in list_ids))
    if None in oids:
        raise InvalidInputError("Invalid purchase list id.")
    found = await marketplace_service.get_purchase_lists(user_id, oids)
    if len(found) != len(oids):
        raise NotFoundError("One of the purchase lists was not found.")
    return oids


async def _detail(session: ChatSessionDocument) -> ChatSessionDetail:
    metas = await dataset_repository.get_metas(session.user_id, session.dataset_ids)
    plists = await marketplace_service.get_purchase_lists(session.user_id, session.purchase_list_ids)
    starter = [(m.filename, m.profile.items[0].item if m.profile.items else None, m.profile.has_waste_data) for m in metas]
    starter_questions = suggestions(starter)
    if plists:
        starter_questions = ["Buy everything on my purchase list at the lowest total price", *starter_questions][:5]
    return ChatSessionDetail(
        id=str(session.id),
        title=session.title or NEW_CHAT_TITLE,
        files=[_attached(m) for m in metas],
        purchase_lists=plists,
        messages=session.messages,
        suggestions=starter_questions,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


# ---- sessions -----------------------------------------------------------------


async def list_sessions(user_id: PydanticObjectId) -> list[ChatSessionSummary]:
    return [_summary(v) for v in await chat_repository.list_for_user(user_id)]


async def create_session(
    user_id: PydanticObjectId, dataset_ids: list[str], purchase_list_ids: list[str] | None = None
) -> ChatSessionDetail:
    session = await chat_repository.create(
        user_id, await _validate_files(user_id, dataset_ids), await _validate_lists(user_id, purchase_list_ids or [])
    )
    return await _detail(session)


async def get_session(user_id: PydanticObjectId, session_id: str) -> ChatSessionDetail:
    return await _detail(await _session(user_id, session_id))


async def update_session(
    user_id: PydanticObjectId,
    session_id: str,
    title: str | None,
    dataset_ids: list[str] | None,
    purchase_list_ids: list[str] | None = None,
) -> ChatSessionDetail:
    session = await _session(user_id, session_id)
    oids = await _validate_files(user_id, dataset_ids) if dataset_ids is not None else None
    lids = await _validate_lists(user_id, purchase_list_ids) if purchase_list_ids is not None else None
    await chat_repository.update(
        session, title=title.strip() if title else None, dataset_ids=oids, purchase_list_ids=lids
    )
    return await _detail(await _session(user_id, session_id))


async def delete_session(user_id: PydanticObjectId, session_id: str) -> None:
    session = await _session(user_id, session_id)
    await chat_repository.delete(session)
    await chat_image_repository.delete_for_session(session.id)
    # Drop the agent's conversation memory too (long-term memories are kept).
    await delete_thread(data_chat_thread(session_id))


def suggestions_for_new_chat() -> list[str]:
    return suggestions([])


# ---- asking -----------------------------------------------------------------------


async def ask(user_id: PydanticObjectId, session_id: str, question: str) -> DataChatReply:
    session = await _session(user_id, session_id)
    question = question.strip()

    metas = await dataset_repository.get_metas(user_id, session.dataset_ids)
    files: list[AnalystFile] = []
    file_context: list[dict] = []
    for meta, name in zip(metas, _display_names(metas), strict=True):
        doc = await dataset_repository.get(user_id, str(meta.id))

        async def latest_plan(dataset_id: PydanticObjectId = meta.id) -> dict:
            job = await job_repository.latest_done(user_id, dataset_id)
            if job is None:
                return {"available": False, "message": "No plan generated for this file yet."}
            return {
                "available": True,
                "generated_at": job.finished_at,
                "forecast": job.forecast.model_dump() if job.forecast else None,
                "report": job.report.model_dump() if job.report else None,
            }

        files.append(AnalystFile(name, tabular.from_records(doc.rows), doc.units, latest_plan))
        file_context.append(
            {
                "file": name,
                "first_date": meta.profile.start_date,
                "last_date": meta.profile.end_date,
                "products": [i.item for i in meta.profile.items],
                "has_waste_data": meta.profile.has_waste_data,
            }
        )

    plists = await marketplace_service.get_purchase_lists(user_id, session.purchase_list_ids)

    async def start_run(list_id: str) -> dict:
        run = await marketplace_service.start_run(user_id, list_id, session_id)
        return {"run_id": run.id, "items": len(run.lines), "status": run.status}

    async def run_status(run_id: str) -> dict:
        run = await marketplace_service.get_run(user_id, run_id)
        return run.model_dump(mode="json", exclude={"lines"})

    ctx = AnalystContext(files, purchase_lists=plists, start_run=start_run, run_status=run_status)
    result = await analyst.answer(user_id, session_id, ctx, session.messages, question, file_context)

    user_msg = ChatMessage(role="user", content=question, at=utcnow())
    image_ids = await chat_image_repository.save_many(user_id, session.id, result.images) if result.images else []
    reply = ChatMessage(
        role="assistant",
        content=result.reply,
        at=utcnow(),
        tools_used=result.tools_used,
        code=result.code,
        images=image_ids,
        procurement_runs=result.procurement_runs,
    )
    title = session.title or _title_from(question)
    await chat_repository.append(session, [user_msg, reply], title=None if session.title else title)
    return DataChatReply(session_id=session_id, title=title, reply=reply)


async def get_image(user_id: PydanticObjectId, image_id: str) -> bytes:
    image = await chat_image_repository.get(user_id, image_id)
    if image is None:
        raise NotFoundError("Image not found.")
    return image.png
