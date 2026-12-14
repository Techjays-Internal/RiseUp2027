"""``/api/demo/*`` routes (M13-T01), mounted through the ``telltale.server.routers`` entry point.

    GET  /api/demo/targets       targets from targets.yaml with status (instrumented or not)
    POST /api/demo/jobs          {target, action: instrument|run|all, mode: replay|live} -> 202
    GET  /api/demo/jobs/{id}     job state (steps, result, error)
    GET  /api/demo/jobs/{id}/telemetry  run KPIs and chart series (D01-T03, read-only)
    POST /api/demo/reset         {keep_scans} -> sandboxes removed, demo data cleared

The orchestrator is created on first use per server runtime. Tests can set
``app.state.demo_actions_factory`` (``(runtime) -> Actions``) to replace the real actions.
"""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from telltale_server.api.errors import ApiError, invalid, not_found
from telltale_server.demo.orchestrator import (
    BadJobRequest,
    DemoOrchestrator,
    TargetBusy,
    TargetNotFound,
)


class DemoJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: str = Field(min_length=1)
    action: Literal["instrument", "run", "all"]
    mode: Literal["replay", "live"] = "replay"


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keep_scans: bool = False


def orchestrator(request: Request) -> DemoOrchestrator:
    rt = request.app.state.rt
    orch = getattr(rt, "demo_orchestrator", None)
    if orch is None:
        from telltale_server.demo.service import build_orchestrator

        factory = getattr(request.app.state, "demo_actions_factory", None)
        orch = build_orchestrator(rt, actions_factory=factory)
        rt.demo_orchestrator = orch
    return orch


def busy(exc: TargetBusy) -> ApiError:
    return ApiError(409, "conflict", str(exc))


def create_demo_router(_ingest: Any = None) -> APIRouter:
    router = APIRouter(prefix="/api/demo", tags=["demo"])

    @router.get("/targets")
    def list_targets(request: Request) -> list[dict[str, Any]]:
        return orchestrator(request).targets()

    @router.post("/jobs", status_code=202)
    async def create_job(request: Request, body: DemoJobRequest) -> dict[str, Any]:
        orch = orchestrator(request)
        try:
            job = await asyncio.to_thread(orch.create, body.target, body.action, body.mode)
        except TargetNotFound as exc:
            raise not_found("demo target", body.target) from exc
        except TargetBusy as exc:
            raise busy(exc) from None
        except BadJobRequest as exc:
            raise invalid(str(exc)) from None
        return job.view()

    @router.get("/jobs/{id}")
    def get_job(request: Request, id: str) -> dict[str, Any]:
        job = orchestrator(request).get(id)
        if job is None:
            raise not_found("demo job", id)
        return job.view()

    @router.get("/jobs/{id}/telemetry")
    def get_job_telemetry(request: Request, id: str) -> dict[str, Any]:
        """D01-T03: KPIs and chart series over a job's run sessions (live while it runs)."""
        from telltale_server.api.telemetry import job_sessions, telemetry

        job = orchestrator(request).get(id)
        if job is None:
            raise not_found("demo job", id)
        st = request.app.state.rt.storage
        out = telemetry(st, job_sessions(st, job.job_id, job.result))
        return {"job_id": job.job_id, "target": job.target, "status": job.status, **out}

    @router.post("/reset")
    async def reset(request: Request, body: ResetRequest | None = None) -> dict[str, Any]:
        orch = orchestrator(request)
        keep = bool(body and body.keep_scans)
        try:
            out = await asyncio.to_thread(orch.reset, keep_scans=keep)
        except TargetBusy as exc:
            raise busy(exc) from None
        return {"reset": True, **out}

    return router
