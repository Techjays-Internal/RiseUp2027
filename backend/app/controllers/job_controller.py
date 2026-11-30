from app.models.user import UserDocument
from app.schemas.job import Job, JobCreate, JobListItem
from app.services import job_service


async def create(user: UserDocument, payload: JobCreate) -> Job:
    return await job_service.create_job(user.id, payload)


async def get(user: UserDocument, job_id: str) -> Job:
    return await job_service.get_job(user.id, job_id)


async def list_all(user: UserDocument, dataset_id: str | None, limit: int) -> list[JobListItem]:
    return await job_service.list_jobs(user.id, dataset_id, limit)
