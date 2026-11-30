"""Upload cleaning pipeline (background).

    upload -> raw stored, status "cleaning" -> quality check
        clean as-is      -> validated -> "ready"
        problems found   -> Data Cleaner agent (sandboxed pandas + strict validation) -> "ready"
        cannot be fixed  -> "failed" (with the reasons)

Nothing reaches charts, plans, TimesFM or chat until the status is "ready".
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging

import pandas as pd
from beanie import PydanticObjectId

from app.agents.data_cleaner import agent as cleaner
from app.repositories import dataset_repository
from app.schemas.dataset import CleaningReport, DatasetProfile
from app.services import analysis_service
from app.utils import quality, tabular
from app.utils.time import utcnow

log = logging.getLogger(__name__)

_queue: asyncio.Queue[PydanticObjectId] | None = None
_worker: asyncio.Task | None = None


# ---- lifecycle ------------------------------------------------------------------------


async def start_worker() -> None:
    global _queue, _worker
    _queue = asyncio.Queue()
    _worker = asyncio.create_task(_loop(), name="cleaning-worker")


async def stop_worker() -> None:
    if _worker is not None:
        _worker.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _worker


async def enqueue(dataset_id: PydanticObjectId) -> None:
    if _queue is None:
        raise RuntimeError("Cleaning worker is not running.")
    await _queue.put(dataset_id)


async def resume_interrupted() -> None:
    """Files left mid-cleaning by a restart are cleaned again (the raw upload is stored)."""
    for dataset_id in await dataset_repository.ids_with_status("cleaning"):
        await dataset_repository.add_cleaning_step(dataset_id, "info", "Resumed after a server restart")
        await enqueue(dataset_id)


async def _loop() -> None:
    assert _queue is not None
    while True:
        dataset_id = await _queue.get()
        try:
            await _clean(dataset_id)
        except Exception as exc:  # never let one file kill the worker
            log.exception("Cleaning %s crashed", dataset_id)
            await _fail(dataset_id, f"Unexpected error: {type(exc).__name__}: {exc}")
        finally:
            _queue.task_done()


# ---- pipeline ---------------------------------------------------------------------------


async def _clean(dataset_id: PydanticObjectId) -> None:
    async def step(kind: str, message: str) -> None:
        await dataset_repository.add_cleaning_step(dataset_id, kind, message)

    doc = await dataset_repository.get_by_id(dataset_id)
    raw = await dataset_repository.get_raw(dataset_id)
    if doc is None or raw is None:
        return
    raw_df = pd.read_csv(io.StringIO(raw.csv), dtype=str, keep_default_na=False)

    await step("info", f"Checking {raw.rows:,} rows × {len(raw.columns)} columns")
    issues = await asyncio.to_thread(quality.assess_raw, raw_df)
    await dataset_repository.update(dataset_id, {"cleaning.issues": issues})

    if not issues:
        try:
            loaded = await asyncio.to_thread(tabular.normalise, pd.read_csv(io.StringIO(raw.csv)))
        except tabular.DataError as exc:
            issues = [str(exc)]
            await dataset_repository.update(dataset_id, {"cleaning.issues": issues})
        else:
            await step("tool_end", "No problems found - file is clean")
            await _finish(dataset_id, loaded, raw.rows, method="validated", summary="The file was already clean.")
            return

    await step("info", f"Found {len(issues)} problem(s) - the Data Cleaner agent is fixing them")
    outcome = await cleaner.run(str(dataset_id), raw.filename, raw_df, raw.csv, issues, step)
    if not outcome.ok:
        await _fail(dataset_id, outcome.error or "Cleaning failed.", attempts=outcome.attempts)
        return
    await _finish(
        dataset_id,
        outcome.data,
        raw.rows,
        method="agent",
        summary=outcome.summary,
        actions=outcome.actions,
        code=outcome.code,
        attempts=outcome.attempts,
    )


async def _finish(
    dataset_id: PydanticObjectId,
    loaded: tabular.LoadedData,
    rows_before: int,
    *,
    method: str,
    summary: str | None,
    actions: list[str] | None = None,
    code: str | None = None,
    attempts: int = 0,
) -> None:
    profile = DatasetProfile.model_validate(analysis_service.profile(loaded.df, loaded.units))
    await dataset_repository.update(
        dataset_id,
        {
            "status": "ready",
            "error": None,
            "layout": loaded.layout,
            "mapping": loaded.mapping,
            "units": loaded.units,
            "profile": profile.model_dump(),
            "rows": tabular.to_records(loaded.df),
            "cleaning.method": method,
            "cleaning.summary": summary,
            "cleaning.actions": actions or [],
            "cleaning.code": code,
            "cleaning.attempts": attempts,
            "cleaning.rows_before": rows_before,
            "cleaning.rows_after": len(loaded.df),  # product-days in the clean table
            "cleaning.finished_at": utcnow(),
        },
    )
    await dataset_repository.add_cleaning_step(dataset_id, "info", "Ready")


async def _fail(dataset_id: PydanticObjectId, error: str, attempts: int = 0) -> None:
    await dataset_repository.update(
        dataset_id,
        {"status": "failed", "error": error[:1000], "cleaning.attempts": attempts, "cleaning.finished_at": utcnow()},
    )
    await dataset_repository.add_cleaning_step(dataset_id, "error", error[:300])


def new_report(rows_before: int) -> CleaningReport:
    return CleaningReport(rows_before=rows_before, started_at=utcnow())
