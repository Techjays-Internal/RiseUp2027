"""Uploads: store the raw file, queue it for cleaning, and serve clean data (per user).

Analysis paths (`load_frame`, `get_series`) only accept datasets whose cleaning
finished - so charts, plans, TimesFM and chat never see unvalidated data.
"""

from __future__ import annotations

import asyncio

import pandas as pd
from beanie import PydanticObjectId

from app.core.config import settings
from app.core.exceptions import InvalidInputError, NotFoundError
from app.models.dataset import DatasetDocument, DatasetMeta, DatasetRawDocument
from app.repositories import dataset_repository
from app.schemas.dataset import DatasetListItem, DatasetSeries, DatasetSummary
from app.services import analysis_service, cleaning_service
from app.utils import quality, tabular

ALLOWED_EXTENSIONS = (".csv", ".xlsx", ".xlsm", ".xls")
NOT_READY = {
    "cleaning": "This file is still being cleaned. Try again in a moment.",
    "failed": "This file couldn't be cleaned. Re-upload a corrected file or retry cleaning.",
}


def _to_summary(doc: DatasetDocument | DatasetMeta) -> DatasetSummary:
    profile = doc.profile.model_dump() if doc.profile else {}
    return DatasetSummary(
        id=str(doc.id),
        filename=doc.filename,
        uploaded_at=doc.uploaded_at,
        status=doc.status,
        error=doc.error,
        cleaning=doc.cleaning,
        layout=doc.layout,
        mapping=doc.mapping,
        **profile,
    )


async def create_from_upload(user_id: PydanticObjectId, filename: str, content: bytes) -> DatasetSummary:
    if not filename.lower().endswith(ALLOWED_EXTENSIONS):
        raise InvalidInputError("Upload a .csv or .xlsx file.")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise InvalidInputError(f"File is larger than {settings.max_upload_mb} MB.")

    raw_df = await asyncio.to_thread(quality.read_raw, filename, content)  # unreadable files fail here (400)
    doc = await dataset_repository.insert(
        DatasetDocument(
            user_id=user_id,
            filename=filename,
            status="cleaning",
            cleaning=cleaning_service.new_report(rows_before=len(raw_df)),
        )
    )
    await dataset_repository.save_raw(
        DatasetRawDocument(
            dataset_id=doc.id,
            user_id=user_id,
            filename=filename,
            csv=raw_df.to_csv(index=False),
            rows=len(raw_df),
            columns=list(raw_df.columns),
        )
    )
    await cleaning_service.enqueue(doc.id)
    return _to_summary(doc)


async def retry_cleaning(user_id: PydanticObjectId, dataset_id: str) -> DatasetSummary:
    meta = await dataset_repository.get_meta(user_id, dataset_id)
    if meta is None:
        raise NotFoundError("Dataset not found.")
    if meta.status == "cleaning":
        raise InvalidInputError("This file is already being cleaned.")
    rows_before = meta.cleaning.rows_before if meta.cleaning else 0
    await dataset_repository.update(
        meta.id,
        {"status": "cleaning", "error": None, "cleaning": cleaning_service.new_report(rows_before or 0).model_dump()},
    )
    await cleaning_service.enqueue(meta.id)
    return await get_summary(user_id, dataset_id)


async def get_summary(user_id: PydanticObjectId, dataset_id: str) -> DatasetSummary:
    meta = await dataset_repository.get_meta(user_id, dataset_id)
    if meta is None:
        raise NotFoundError("Dataset not found.")
    return _to_summary(meta)


async def list_datasets(user_id: PydanticObjectId, limit: int = 20) -> list[DatasetListItem]:
    return [
        DatasetListItem(
            id=str(m.id),
            filename=m.filename,
            uploaded_at=m.uploaded_at,
            status=m.status,
            start_date=m.profile.start_date if m.profile else None,
            end_date=m.profile.end_date if m.profile else None,
            days=m.profile.days if m.profile else None,
            item_count=m.profile.item_count if m.profile else None,
        )
        for m in await dataset_repository.list_recent(user_id, limit)
    ]


async def load_frame(user_id: PydanticObjectId, dataset_id: str) -> tuple[pd.DataFrame, dict[str, str], DatasetDocument]:
    """Return (clean daily dataframe, units per item, document). Ready datasets only."""
    doc = await dataset_repository.get(user_id, dataset_id, ready_only=False)
    if doc is None:
        raise NotFoundError("Dataset not found.")
    if doc.status != "ready":
        raise InvalidInputError(NOT_READY[doc.status])
    return tabular.from_records(doc.rows), doc.units, doc


async def get_series(user_id: PydanticObjectId, dataset_id: str) -> DatasetSeries:
    df, units, doc = await load_frame(user_id, dataset_id)
    data = await asyncio.to_thread(analysis_service.series, df, units)
    return DatasetSeries(dataset_id=str(doc.id), **data)
