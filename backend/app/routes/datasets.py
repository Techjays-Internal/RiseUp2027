from fastapi import APIRouter, Depends, File, Query, UploadFile, status

from app.controllers import dataset_controller
from app.models.user import UserDocument
from app.routes.deps import current_user
from app.schemas.dataset import DatasetListItem, DatasetSeries, DatasetSummary

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.post("", response_model=DatasetSummary, status_code=status.HTTP_202_ACCEPTED)
async def upload_dataset(
    file: UploadFile = File(..., description="Sales history as .csv or .xlsx"),
    user: UserDocument = Depends(current_user),
) -> DatasetSummary:
    """Store the upload and start cleaning in the background. Poll GET /datasets/{id} until status is "ready"."""
    return await dataset_controller.upload(user, file)


@router.get("", response_model=list[DatasetListItem])
async def list_datasets(
    limit: int = Query(20, ge=1, le=100), user: UserDocument = Depends(current_user)
) -> list[DatasetListItem]:
    return await dataset_controller.list_all(user, limit)


@router.get("/{dataset_id}", response_model=DatasetSummary)
async def get_dataset(dataset_id: str, user: UserDocument = Depends(current_user)) -> DatasetSummary:
    return await dataset_controller.get(user, dataset_id)


@router.get("/{dataset_id}/series", response_model=DatasetSeries)
async def get_series(dataset_id: str, user: UserDocument = Depends(current_user)) -> DatasetSeries:
    """Daily sold/wasted per product on a shared date axis, for dashboard charts."""
    return await dataset_controller.series(user, dataset_id)


@router.post("/{dataset_id}/clean", response_model=DatasetSummary, status_code=status.HTTP_202_ACCEPTED)
async def retry_cleaning(dataset_id: str, user: UserDocument = Depends(current_user)) -> DatasetSummary:
    """Run cleaning again from the stored raw upload (e.g. after a failure)."""
    return await dataset_controller.retry_cleaning(user, dataset_id)
