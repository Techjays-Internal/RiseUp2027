"""Data access for jobs (Beanie). API-facing reads are scoped to the owner;
the background worker updates jobs by id."""

from __future__ import annotations

from typing import Any

from beanie import PydanticObjectId
from beanie.operators import In, Push, Set

from app.models.job import JobDocument, JobListView
from app.schemas.job import JobStep, StepKind
from app.utils.ids import parse_id
from app.utils.time import utcnow


async def insert(doc: JobDocument) -> JobDocument:
    return await doc.insert()


async def get_for_user(user_id: PydanticObjectId, job_id: str) -> JobDocument | None:
    oid = parse_id(job_id)
    if oid is None:
        return None
    return await JobDocument.find_one(JobDocument.id == oid, JobDocument.user_id == user_id)


async def get(job_id: str) -> JobDocument | None:
    """Worker-only: unscoped read by id."""
    oid = parse_id(job_id)
    return None if oid is None else await JobDocument.get(oid)


async def list_recent(user_id: PydanticObjectId, dataset_id: str | None = None, limit: int = 20) -> list[JobListView]:
    filters = [JobDocument.user_id == user_id]
    if dataset_id and (oid := parse_id(dataset_id)):
        filters.append(JobDocument.dataset_id == oid)
    return await JobDocument.find(*filters).sort(-JobDocument.created_at).limit(limit).project(JobListView).to_list()


async def latest_done(user_id: PydanticObjectId, dataset_id: PydanticObjectId) -> JobDocument | None:
    return (
        await JobDocument.find(
            JobDocument.user_id == user_id, JobDocument.dataset_id == dataset_id, JobDocument.status == "done"
        )
        .sort(-JobDocument.created_at)
        .first_or_none()
    )


async def update(job_id: str, fields: dict[str, Any]) -> None:
    """Atomic $set of top-level fields (values must be BSON-ready, e.g. model_dump())."""
    await JobDocument.find_one(JobDocument.id == parse_id(job_id)).update(Set(fields))


async def add_step(job_id: str, kind: StepKind, message: str) -> None:
    step = JobStep(at=utcnow(), kind=kind, message=message[:500])
    await JobDocument.find_one(JobDocument.id == parse_id(job_id)).update(Push({JobDocument.steps: step.model_dump()}))


async def fail_unfinished(reason: str) -> int:
    """Mark jobs left queued/running by a previous process as failed."""
    result = await JobDocument.find(In(JobDocument.status, ["queued", "running"])).update_many(
        Set({JobDocument.status: "failed", JobDocument.error: reason, JobDocument.finished_at: utcnow()})
    )
    return getattr(result, "modified_count", 0) or 0
