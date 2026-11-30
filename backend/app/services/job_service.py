"""Forecast jobs: created by the API, run by the agent in a background worker.

POST /jobs stores the job and puts its id on an asyncio queue, then returns.
A single worker task on the app's event loop takes jobs one at a time (each run
uses the CLI subscription behind SubAPI; TimesFM runs in its own service).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from beanie import PydanticObjectId

from app.agents.demand_planner import agent as demand_planner
from app.core.exceptions import InvalidInputError, NotFoundError
from app.models.job import JobDocument
from app.repositories import dataset_repository, job_repository
from app.schemas.job import Job, JobCreate, JobListItem, JobStep, StepKind
from app.services import dataset_service
from app.utils.time import utcnow

log = logging.getLogger(__name__)

_queue: asyncio.Queue[str] | None = None
_worker: asyncio.Task | None = None


def _to_job(doc: JobDocument) -> Job:
    data = doc.model_dump(exclude={"id", "revision_id", "dataset_id", "user_id"})
    return Job(id=str(doc.id), dataset_id=str(doc.dataset_id), **data)


# ---- API-facing -------------------------------------------------------------


async def create_job(user_id: PydanticObjectId, payload: JobCreate) -> Job:
    dataset = await dataset_repository.get_meta(user_id, payload.dataset_id)
    if dataset is None:
        raise NotFoundError("Dataset not found.")
    if dataset.status != "ready":
        raise InvalidInputError(dataset_service.NOT_READY[dataset.status])
    doc = await job_repository.insert(
        JobDocument(
            user_id=user_id,
            dataset_id=dataset.id,
            dataset_filename=dataset.filename,
            notes=payload.notes,
            steps=[JobStep(at=utcnow(), kind="info", message="Queued")],
        )
    )
    if _queue is None:
        raise RuntimeError("Job worker is not running.")
    await _queue.put(str(doc.id))
    return _to_job(doc)


async def get_job(user_id: PydanticObjectId, job_id: str) -> Job:
    doc = await job_repository.get_for_user(user_id, job_id)
    if doc is None:
        raise NotFoundError("Job not found.")
    return _to_job(doc)


async def list_jobs(user_id: PydanticObjectId, dataset_id: str | None = None, limit: int = 20) -> list[JobListItem]:
    return [
        JobListItem(
            id=str(v.id),
            dataset_id=str(v.dataset_id),
            dataset_filename=v.dataset_filename,
            status=v.status,
            created_at=v.created_at,
            finished_at=v.finished_at,
            target_date=v.target_date,
        )
        for v in await job_repository.list_recent(user_id, dataset_id, limit)
    ]


# ---- worker lifecycle ---------------------------------------------------------


async def start_worker() -> None:
    global _queue, _worker
    _queue = asyncio.Queue()
    _worker = asyncio.create_task(_worker_loop(), name="job-worker")


async def stop_worker() -> None:
    if _worker is not None:
        _worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _worker


async def recover_interrupted() -> None:
    """Jobs that were in flight when the server stopped can't resume."""
    n = await job_repository.fail_unfinished("Interrupted: the server restarted before this job finished.")
    if n:
        log.warning("Marked %d interrupted job(s) as failed", n)


async def _worker_loop() -> None:
    assert _queue is not None
    while True:
        job_id = await _queue.get()
        try:
            await _run_job(job_id)
        except Exception:  # never let one job kill the worker
            log.exception("Unhandled error in job %s", job_id)
        finally:
            _queue.task_done()


async def _run_job(job_id: str) -> None:
    async def log_step(kind: StepKind, message: str) -> None:
        await job_repository.add_step(job_id, kind, message)

    await job_repository.update(job_id, {"status": "running", "started_at": utcnow()})
    try:
        job = await job_repository.get(job_id)
        df, units, _ = await dataset_service.load_frame(job.user_id, str(job.dataset_id))
        await log_step("info", f"Loaded {df['item'].nunique()} items over {df['date'].nunique()} days")

        outcome = await demand_planner.run(job.user_id, job_id, df, units, job.notes, log_step)

        await job_repository.update(
            job_id,
            {
                "status": "done",
                "finished_at": utcnow(),
                "forecast": outcome.forecast.model_dump(),
                "report": outcome.report.model_dump() if outcome.report else None,
                "raw_answer": outcome.raw_answer,
            },
        )
        await log_step("info", "Finished")
    except Exception as exc:
        log.exception("Job %s failed", job_id)
        message = f"{type(exc).__name__}: {exc}"
        await log_step("error", message)
        await job_repository.update(job_id, {"status": "failed", "finished_at": utcnow(), "error": message[:1000]})
