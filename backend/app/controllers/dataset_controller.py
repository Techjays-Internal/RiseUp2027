from fastapi import UploadFile

from app.models.user import UserDocument
from app.schemas.dataset import DatasetListItem, DatasetSeries, DatasetSummary
from app.services import dataset_service


async def upload(user: UserDocument, file: UploadFile) -> DatasetSummary:
    content = await file.read()
    return await dataset_service.create_from_upload(user.id, file.filename or "upload", content)


async def retry_cleaning(user: UserDocument, dataset_id: str) -> DatasetSummary:
    return await dataset_service.retry_cleaning(user.id, dataset_id)


async def get(user: UserDocument, dataset_id: str) -> DatasetSummary:
    return await dataset_service.get_summary(user.id, dataset_id)


async def list_all(user: UserDocument, limit: int) -> list[DatasetListItem]:
    return await dataset_service.list_datasets(user.id, limit)


async def series(user: UserDocument, dataset_id: str) -> DatasetSeries:
    return await dataset_service.get_series(user.id, dataset_id)
