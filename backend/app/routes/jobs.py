from fastapi import APIRouter, Depends, Query, status

from app.controllers import job_controller
from app.models.user import UserDocument
from app.routes.deps import current_user
from app.schemas.job import Job, JobCreate, JobListItem

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=Job, status_code=status.HTTP_202_ACCEPTED)
async def create_job(payload: JobCreate, user: UserDocument = Depends(current_user)) -> Job:
    """Queue a background forecast run. Poll GET /jobs/{id} for progress."""
    return await job_controller.create(user, payload)


@router.get("", response_model=list[JobListItem])
async def list_jobs(
    dataset_id: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    user: UserDocument = Depends(current_user),
) -> list[JobListItem]:
    return await job_controller.list_all(user, dataset_id, limit)


@router.get("/{job_id}", response_model=Job)
async def get_job(job_id: str, user: UserDocument = Depends(current_user)) -> Job:
    return await job_controller.get(user, job_id)
