"""Data access for purchase lists, procurement runs, negotiation threads and live events."""

from __future__ import annotations

from typing import Any

from beanie import PydanticObjectId
from beanie.operators import Push, Set

from app.models.procurement import (
    NegotiationThreadDocument as Thread,
)
from app.models.procurement import (
    ProcurementEventDocument as Event,
)
from app.models.procurement import (
    ProcurementRunDocument as Run,
)
from app.models.procurement import (
    PurchaseListDocument as PList,
)
from app.schemas.procurement import ThreadMessage
from app.utils.ids import parse_id
from app.utils.time import utcnow

# ---- purchase lists ----------------------------------------------------------------------


async def create_list(doc: PList) -> PList:
    return await doc.insert()


async def get_list(user_id: PydanticObjectId, list_id: str) -> PList | None:
    oid = parse_id(list_id)
    return None if oid is None else await PList.find_one(PList.id == oid, PList.user_id == user_id)


async def lists_for_user(user_id: PydanticObjectId, limit: int = 30) -> list[PList]:
    return await PList.find(PList.user_id == user_id).sort(-PList.created_at).limit(limit).to_list()


# ---- runs ------------------------------------------------------------------------------------


async def create_run(doc: Run) -> Run:
    return await doc.insert()


async def get_run(run_id: str | PydanticObjectId) -> Run | None:
    oid = parse_id(str(run_id))
    return None if oid is None else await Run.get(oid)


async def get_run_for_buyer(buyer_id: PydanticObjectId, run_id: str) -> Run | None:
    oid = parse_id(run_id)
    return None if oid is None else await Run.find_one(Run.id == oid, Run.buyer_id == buyer_id)


async def runs_for_buyer(buyer_id: PydanticObjectId, limit: int = 30) -> list[Run]:
    return await Run.find(Run.buyer_id == buyer_id).sort(-Run.created_at).limit(limit).to_list()


async def update_run(run_id: PydanticObjectId, fields: dict[str, Any]) -> None:
    await Run.find_one(Run.id == run_id).update(Set(fields))


async def fail_running(reason: str) -> int:
    res = await Run.find(Run.status == "running").update_many(
        Set({Run.status: "failed", Run.error: reason, Run.finished_at: utcnow()})
    )
    return getattr(res, "modified_count", 0) or 0


# ---- threads -----------------------------------------------------------------------------------


async def create_thread(doc: Thread) -> Thread:
    return await doc.insert()


async def get_thread(thread_id: str | PydanticObjectId) -> Thread | None:
    oid = parse_id(str(thread_id))
    return None if oid is None else await Thread.get(oid)


async def threads_for_run(run_id: PydanticObjectId) -> list[Thread]:
    return await Thread.find(Thread.run_id == run_id).sort(+Thread.seller_name).to_list()


async def threads_for_seller(seller_id: PydanticObjectId, limit: int = 50) -> list[Thread]:
    return await Thread.find(Thread.seller_id == seller_id).sort(-Thread.created_at).limit(limit).to_list()


async def add_message(thread_id: PydanticObjectId, message: ThreadMessage) -> None:
    await Thread.find_one(Thread.id == thread_id).update(
        Push({Thread.messages: message.model_dump()}), Set({Thread.updated_at: utcnow()})
    )


async def update_thread(thread_id: PydanticObjectId, fields: dict[str, Any]) -> None:
    await Thread.find_one(Thread.id == thread_id).update(Set({**fields, "updated_at": utcnow()}))


# ---- events ---------------------------------------------------------------------------------------


async def insert_event(doc: Event) -> Event:
    return await doc.insert()


async def events_after(run_id: PydanticObjectId, after: int, thread_ids: list[PydanticObjectId] | None = None) -> list[Event]:
    filters = [Event.run_id == run_id, Event.seq > after]
    if thread_ids is not None:  # a seller's view: their threads + the run's start/end markers
        filters.append({"$or": [{"thread_id": {"$in": thread_ids}}, {"type": {"$in": ["run_completed", "run_failed"]}}]})
    return await Event.find(*filters).sort(+Event.seq).to_list()


async def last_seq(run_id: PydanticObjectId) -> int:
    last = await Event.find(Event.run_id == run_id).sort(-Event.seq).first_or_none()
    return last.seq if last else 0
