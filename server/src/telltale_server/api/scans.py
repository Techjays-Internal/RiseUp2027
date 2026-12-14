"""Scan APIs (M09-T03): history, report, offline import and triggering a scan.

``POST /api/scans`` runs the scanner (``telltale_scanner.graph.run_scan``, M07/M08) in a
background thread and publishes ``scan.progress`` events. The scanner has no per-node
callback yet, so progress is published when the scan starts (snapshot running), for every
node that reported (from the scan's agent reports) and at the end (write done/failed).
Scan endpoints are synced into storage; endpoints a human renamed keep their locked name.

M13 (contract request R6): ``type: targeted`` with ``endpoint_id`` scans one unfitted pipe
through M08's ``TargetedScanner``: a runtime-seen unfitted event (``uf_…``, see R7 in
``read.py``) or a stored endpoint with status ``unfitted``/``provisional``. ``repo_path``
defaults to the repo's known path (``server.repos`` or a scan through this server). The
scanner picks its own scan id; the stored report is re-keyed to the id this API returned.
"""

from __future__ import annotations

import asyncio
import importlib
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

import structlog
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from telltale_core.models import ScanReport
from telltale_core.schema import EndpointStatus
from telltale_server.api.errors import invalid, not_found
from telltale_server.api.read import runtime
from telltale_server.api.write import remember_repo_path, repo_paths
from telltale_server.app.runtime import Runtime
from telltale_server.storage.duckdb_store import DuckDBStorage

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api")

SCAN_NODES = ("snapshot", "discover", "aggregate", "name", "plan", "patch", "verify", "write")
# Scanner agent names -> the contract's node names (ScanProgressEvent.node).
AGENT_NODES = {
    "snapshot": "snapshot",
    "aggregate": "aggregate",
    "name": "name",
    "naming": "name",
    "plan": "plan",
    "patch": "patch",
    "verify": "verify",
    "write": "write",
}


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repo_path: str | None = Field(default=None, min_length=1)
    type: Literal["full", "diff", "targeted"] = "full"
    endpoint_id: str | None = Field(default=None, min_length=1)
    repo_id: str | None = Field(default=None, min_length=1)
    # H03 confirmation gate for the targeted commit: the request itself is the user's
    # confirmation (the dashboard's "patch" action); send false to preview without committing.
    confirm: bool = True


TARGETABLE = (EndpointStatus.UNFITTED, EndpointStatus.PROVISIONAL)
# TargetedScanner outcomes that end a scan well (counting = below the provisional threshold).
TARGETED_OK = ("patched", "provisional", "counting", "succeeded")


def scan_summary(report: ScanReport) -> dict[str, Any]:
    data = report.model_dump(
        mode="json",
        include={
            "scan_id",
            "repo_id",
            "commit_sha",
            "type",
            "status",
            "started_at",
            "finished_at",
            "coverage_before",
            "coverage_after",
        },
    )
    data["endpoints"] = len(report.endpoints)
    data["regression_alerts"] = len(report.regression_alerts)
    return data


def store_scan(storage: DuckDBStorage, report: ScanReport) -> ScanReport:
    """Store the report and sync its endpoints; human-locked names in storage win."""
    with storage.transaction():
        storage.insert_scan(report)
        stored = storage.get_endpoints(ep.endpoint_id for ep in report.endpoints)
        for ep in report.endpoints:
            old = stored.get(ep.endpoint_id)
            if old is not None and old.name_locked:
                ep = ep.model_copy(
                    update={
                        "name": old.name,
                        "description": old.description,
                        "name_source": old.name_source,
                        "name_locked": True,
                        "named_at": old.named_at,
                    }
                )
            storage.upsert_endpoint(ep)
    return report


def load_scanner() -> Any:
    """The scanner's ``run_scan``; raises ``ImportError`` when telltale-scanner isn't
    installed in this server."""
    return importlib.import_module("telltale_scanner.graph").run_scan


def load_targeted_scanner() -> Any:
    """M08's ``TargetedScanner`` class; ``ImportError`` without telltale-scanner."""
    return importlib.import_module("telltale_scanner.diff.targeted").TargetedScanner


def targeted_event(storage: DuckDBStorage, endpoint_id: str) -> tuple[Any, int]:
    """(an ``UnfittedDetected``-shaped event, occurrences so far) for an unfitted event id or
    an unfitted/provisional endpoint. Raises 404 / 422 ``ApiError``."""
    if endpoint_id.startswith("uf_"):
        rows = storage.query(
            "SELECT event_id, kind, repo_id, session_id, model, frame_file, frame_function, "
            "frame_line, occurrences, last_span_id FROM unfitted_events WHERE event_id = ?",
            [endpoint_id],
        )
        if not rows:
            raise not_found("unfitted endpoint", endpoint_id)
        r = rows[0]
        frame = (
            {"file": r["frame_file"], "function": r["frame_function"], "line": r["frame_line"]}
            if r["frame_file"]
            else None
        )
        ev = SimpleNamespace(
            event_id=r["event_id"],
            kind=r["kind"],
            repo_id=r["repo_id"],
            session_id=r["session_id"],
            model=r["model"],
            frame=frame,
            span_id=r["last_span_id"],
        )
        return ev, int(r["occurrences"] or 0)
    ep = storage.get_endpoints([endpoint_id]).get(endpoint_id)
    if ep is None:
        raise not_found("endpoint", endpoint_id)
    if ep.status not in TARGETABLE:
        raise invalid(
            f"endpoint_id: {endpoint_id} is {ep.status}; a targeted scan needs an unfitted or "
            "provisional endpoint (use a full or diff scan)"
        )
    symbol = (ep.symbol or "").split(".")[-1] or None
    ev = SimpleNamespace(
        event_id=endpoint_id,
        kind="frame" if ep.file else "span",
        repo_id=ep.repo_id,
        session_id=None,
        model=None if ep.file else ep.symbol,
        frame={"file": ep.file, "function": symbol, "line": None} if ep.file else None,
        span_id=None,
    )
    return ev, max(int(ep.calls or 0), 1)


@router.get("/scans")
def list_scans(request: Request) -> list[dict[str, Any]]:
    return [scan_summary(r) for r in runtime(request).storage.list_scans(limit=500)]


@router.get("/scans/{id}")
def get_scan(request: Request, id: str) -> dict[str, Any]:
    report = runtime(request).storage.get_scan(id)
    if report is None:
        raise not_found("scan", id)
    return report.model_dump(mode="json")


@router.post("/scans/import", status_code=201)
async def import_scan(request: Request) -> dict[str, Any]:
    rt = runtime(request)
    try:
        report = ScanReport.model_validate_json(await request.body())
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(p) for p in first["loc"]) or "report"
        raise invalid(f"scan report: {loc}: {first['msg']}") from None
    await asyncio.to_thread(store_scan, rt.storage, report)
    return scan_summary(report)


@router.post("/scans", status_code=202)
async def start_scan(request: Request, body: ScanRequest) -> Any:
    rt = runtime(request)
    try:
        run_scan = load_scanner()
    except ImportError:
        return JSONResponse(
            {
                "error": "scanner_unavailable",
                "detail": "install telltale-scanner in the server to trigger scans",
            },
            status_code=501,
        )
    if body.type == "targeted":
        return await _start_targeted(rt, body)
    if body.repo_path is None:
        raise invalid("repo_path: required for a full or diff scan")
    repo = Path(body.repo_path).expanduser()
    if not repo.is_dir():
        raise invalid(f"repo_path: {body.repo_path} is not a directory")
    scan_id = f"sc_{uuid.uuid4().hex[:8]}"
    rt.spawn(_run(rt, run_scan, repo.resolve(), body.type, scan_id), name=f"scan-{scan_id}")
    return {"scan_id": scan_id}


async def _start_targeted(rt: Runtime, body: ScanRequest) -> Any:
    if body.endpoint_id is None:
        raise invalid("endpoint_id: required for a targeted scan")
    ev, occurrences = await asyncio.to_thread(targeted_event, rt.storage, body.endpoint_id)
    repo_id = body.repo_id or ev.repo_id
    path = body.repo_path
    if path is None:
        known = await asyncio.to_thread(repo_paths, rt.storage, rt.settings.server.repos)
        path = known.get(repo_id or "")
    if path is None:
        raise invalid(
            f"repo_path: the local path of repo {repo_id or '(unknown)'} is not known; pass "
            "repo_path or set server.repos"
        )
    repo = Path(path).expanduser()
    if not repo.is_dir():
        raise invalid(f"repo_path: {path} is not a directory")
    try:
        scanner_cls = load_targeted_scanner()
    except ImportError:
        return JSONResponse(
            {
                "error": "scanner_unavailable",
                "detail": "install telltale-scanner in the server to trigger scans",
            },
            status_code=501,
        )
    scan_id = f"sc_{uuid.uuid4().hex[:8]}"
    rt.spawn(
        _run_targeted(
            rt, scanner_cls, repo.resolve(), repo_id, ev, occurrences, scan_id, body.confirm
        ),
        name=f"scan-{scan_id}",
    )
    return {"scan_id": scan_id}


def _progress(rt: Runtime, scan_id: str, node: str, status: str, detail: str | None = None) -> None:
    rt.bus.publish("scan.progress", scan_id=scan_id, node=node, status=status, detail=detail)


async def _run(rt: Runtime, run_scan: Any, repo: Path, mode: str, scan_id: str) -> None:
    _progress(rt, scan_id, "snapshot", "running", str(repo.name))
    try:
        result = await asyncio.to_thread(
            run_scan,
            repo,
            mode=mode,
            settings=rt.settings,
            dry_run=False,
            write_manifest_file=True,
            scan_id=scan_id,
        )
    except Exception as exc:
        log.warning("scan.failed", scan_id=scan_id, error=str(exc)[:300])
        _progress(rt, scan_id, "snapshot", "failed", str(exc)[:300])
        return
    report: ScanReport = result.report
    try:
        await asyncio.to_thread(store_scan, rt.storage, report)
        await asyncio.to_thread(remember_repo_path, rt.storage, report.repo_id, str(repo))
    except Exception as exc:
        log.warning("scan.store_failed", scan_id=scan_id, error=str(exc)[:300])
        _progress(rt, scan_id, "write", "failed", str(exc)[:300])
        return
    seen: set[str] = {"snapshot"}
    _progress(rt, scan_id, "snapshot", "done")
    for agent in report.agent_reports:
        node = AGENT_NODES.get(agent.agent, "discover")
        if node in seen:
            continue
        seen.add(node)
        _progress(rt, scan_id, node, "failed" if agent.errors else "done")
    _progress(rt, scan_id, "write", "done", f"{len(report.endpoints)} endpoints")


async def _run_targeted(
    rt: Runtime,
    scanner_cls: Any,
    repo: Path,
    repo_id: str | None,
    ev: Any,
    occurrences: int,
    scan_id: str,
    confirm: bool = True,
) -> None:
    _progress(rt, scan_id, "snapshot", "running", f"targeted: {ev.event_id}")

    def work() -> Any:
        from telltale_scanner.harness.confirm import AutoConfirm, Decline

        gate = (
            AutoConfirm(f"API: POST /scans targeted {ev.event_id} (confirm=true)")
            if confirm
            else Decline("API: confirm=false (preview only)")
        )
        scanner = scanner_cls(
            repo,
            settings=rt.settings,
            storage=rt.storage,
            repo_id=repo_id,
            background=False,
            confirm=gate,
        )
        # Calls already seen count toward the provisional threshold (code outside the repo).
        key = str(ev.model or (ev.frame or {}).get("function") or "unknown")
        if occurrences > 1:
            scanner.counts[key] = occurrences - 1
        return scanner.handle(ev)

    try:
        outcome = await asyncio.to_thread(work)
    except Exception as exc:
        log.warning("scan.targeted_failed", scan_id=scan_id, error=str(exc)[:300])
        _progress(rt, scan_id, "snapshot", "failed", str(exc)[:300])
        return
    _progress(rt, scan_id, "snapshot", "done")
    if outcome.report is not None:
        report = outcome.report.model_copy(update={"scan_id": scan_id})
        try:
            await asyncio.to_thread(store_scan, rt.storage, report)
            await asyncio.to_thread(remember_repo_path, rt.storage, report.repo_id, str(repo))
        except Exception as exc:
            log.warning("scan.store_failed", scan_id=scan_id, error=str(exc)[:300])
            _progress(rt, scan_id, "write", "failed", str(exc)[:300])
            return
    ok = outcome.action in TARGETED_OK
    detail = f"{outcome.action}: {outcome.reason}"[:300]
    _progress(rt, scan_id, "write", "done" if ok else "failed", detail)


__all__ = [
    "SCAN_NODES",
    "load_scanner",
    "load_targeted_scanner",
    "router",
    "scan_summary",
    "store_scan",
    "targeted_event",
]
