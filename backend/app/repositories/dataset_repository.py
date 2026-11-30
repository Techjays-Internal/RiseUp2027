"""Data access for datasets (Beanie). Every API-facing query is scoped to the owner;
analysis paths only ever see datasets whose cleaning finished (`ready`)."""

from __future__ import annotations

from typing import Any

from beanie import PydanticObjectId
from beanie.operators import Push, Set

from app.models.dataset import READY_FILTER, DatasetDocument, DatasetMeta, DatasetRawDocument
from app.schemas.dataset import CleaningStep
from app.utils.ids import parse_id
from app.utils.time import utcnow


async def insert(doc: DatasetDocument) -> DatasetDocument:
    return await doc.insert()


async def get(user_id: PydanticObjectId, dataset_id: str, *, ready_only: bool = True) -> DatasetDocument | None:
    """Full document, including rows."""
    oid = parse_id(dataset_id)
    if oid is None:
        return None
    filters = [DatasetDocument.id == oid, DatasetDocument.user_id == user_id]
    if ready_only:
        filters.append(READY_FILTER)
    return await DatasetDocument.find_one(*filters)


async def get_by_id(dataset_id: PydanticObjectId) -> DatasetDocument | None:
    """Worker-only: unscoped read."""
    return await DatasetDocument.get(dataset_id)


async def get_meta(user_id: PydanticObjectId, dataset_id: str, *, ready_only: bool = False) -> DatasetMeta | None:
    """Document without rows (any status unless `ready_only`)."""
    oid = parse_id(dataset_id)
    if oid is None:
        return None
    filters = [DatasetDocument.id == oid, DatasetDocument.user_id == user_id]
    if ready_only:
        filters.append(READY_FILTER)
    return await DatasetDocument.find_one(*filters).project(DatasetMeta)


async def get_metas(user_id: PydanticObjectId, dataset_ids: list[PydanticObjectId]) -> list[DatasetMeta]:
    """Several READY files without rows, in the order requested (missing / not-owned / not-ready skipped)."""
    if not dataset_ids:
        return []
    found = await DatasetDocument.find(
        {"_id": {"$in": dataset_ids}}, DatasetDocument.user_id == user_id, READY_FILTER
    ).project(DatasetMeta).to_list()
    by_id = {m.id: m for m in found}
    return [by_id[i] for i in dataset_ids if i in by_id]


async def list_recent(user_id: PydanticObjectId, limit: int = 20) -> list[DatasetMeta]:
    """All of the user's files, any status (the UI shows cleaning progress)."""
    return (
        await DatasetDocument.find(DatasetDocument.user_id == user_id)
        .sort(-DatasetDocument.uploaded_at)
        .limit(limit)
        .project(DatasetMeta)
        .to_list()
    )


async def update(dataset_id: PydanticObjectId, fields: dict[str, Any]) -> None:
    await DatasetDocument.find_one(DatasetDocument.id == dataset_id).update(Set(fields))


async def add_cleaning_step(dataset_id: PydanticObjectId, kind: str, message: str) -> None:
    step = CleaningStep(at=utcnow(), kind=kind, message=message[:400])
    await DatasetDocument.find_one(DatasetDocument.id == dataset_id).update(
        Push({"cleaning.steps": step.model_dump()})
    )


async def ids_with_status(status: str) -> list[PydanticObjectId]:
    docs = await DatasetDocument.find(DatasetDocument.status == status).project(DatasetMeta).to_list()
    return [d.id for d in docs]


# ---- raw uploads -------------------------------------------------------------------


async def save_raw(raw: DatasetRawDocument) -> None:
    await raw.insert()


async def get_raw(dataset_id: PydanticObjectId) -> DatasetRawDocument | None:
    return await DatasetRawDocument.find_one(DatasetRawDocument.dataset_id == dataset_id)
