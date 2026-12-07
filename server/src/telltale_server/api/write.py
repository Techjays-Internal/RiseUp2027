"""Write APIs (M09-T03): verdicts (stored as training labels) and endpoint renames.

A rename locks the name (``name_locked``), records a history row and, when the repo's local
path is known, writes the new name back to the repo's ``telltale.yaml`` (the source of
truth; a rescan keeps locked names, ``merge_names``). Repo paths come from
``server.repos`` in config and from scans started through this server.
"""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import structlog
from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from telltale_core.manifest import ManifestError, load_manifest, save_manifest
from telltale_core.models import EndpointRecord, NameSource
from telltale_server.api.errors import ApiError, not_found
from telltale_server.api.read import runtime
from telltale_server.api.views import clean
from telltale_server.storage.duckdb_store import DuckDBStorage

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api")

MANIFEST_FILE = "telltale.yaml"
REPO_PATH_SOURCE = "server"
REPO_PATH_KIND = "repo_path"


class VerdictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdict: Literal["confirmed", "false_positive"]
    note: str | None = Field(default=None, max_length=2000)
    force: bool = False


class EndpointUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=40)
    description: str | None = Field(default=None, max_length=200)

    @field_validator("name")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be empty")
        return v


# --- verdicts and labels ----------------------------------------------------------------


@router.post("/findings/{id}/verdict")
async def set_verdict(request: Request, id: str, body: VerdictRequest) -> dict[str, Any]:
    rt = runtime(request)
    finding = await asyncio.to_thread(rt.storage.get_finding, id)
    if finding is None:
        raise not_found("finding", id)
    if finding.verdict is not None and not body.force:
        raise ApiError(
            409, "already_decided", f"finding {id} is {finding.verdict}; send force=true to change"
        )
    note = clean(body.note) if body.note else None
    updated = await asyncio.to_thread(rt.storage.set_verdict, id, body.verdict, "reviewer", note)
    assert updated is not None
    view = (await asyncio.to_thread(rt.views.finding_summaries, [updated]))[0]
    rt.bus.publish("finding.updated", finding=view)
    return view


def training_labels(storage: DuckDBStorage) -> list[dict[str, Any]]:
    """Reviewer verdicts as training labels: redacted context of the first reading's span."""
    rows = storage.query(
        "SELECT f.finding_id, f.sensor, f.label, f.verdict, f.verdict_at, r.model_version, "
        "p.input_redacted, p.output_redacted, r.evidence_excerpt FROM findings f "
        "LEFT JOIN readings r ON r.reading_id = f.first_reading "
        "LEFT JOIN spans s ON s.span_id = r.span_id "
        "LEFT JOIN payloads p ON p.payload_hash = s.payload_hash "
        "WHERE f.verdict IS NOT NULL ORDER BY f.verdict_at, f.finding_id"
    )
    out = []
    for r in rows:
        context = r["input_redacted"] or r["output_redacted"] or r["evidence_excerpt"]
        at = r["verdict_at"]
        out.append(
            {
                "finding_id": r["finding_id"],
                "sensor": r["sensor"],
                "label": r["label"],
                "verdict": r["verdict"],
                "model_version": r["model_version"],
                "context_redacted": clean(context),
                "verdict_at": at.isoformat() if isinstance(at, datetime) else at,
            }
        )
    return out


@router.get("/labels/export")
def export_labels(request: Request) -> list[dict[str, Any]]:
    return training_labels(runtime(request).storage)


# --- repo paths ---------------------------------------------------------------------------


def repo_paths(storage: DuckDBStorage, configured: dict[str, str]) -> dict[str, str]:
    """repo_id -> local path: learned from scans (newest wins), then config overrides."""
    paths: dict[str, str] = {}
    for row in storage.list_extra(REPO_PATH_SOURCE):
        payload = row.get("payload") or {}
        if row.get("kind") == REPO_PATH_KIND and payload.get("repo_id") and payload.get("path"):
            paths[payload["repo_id"]] = payload["path"]
    paths.update(configured)
    return paths


def remember_repo_path(storage: DuckDBStorage, repo_id: str, path: str) -> None:
    extra_id = "rp_" + hashlib.sha256(f"{repo_id}|{path}".encode()).hexdigest()[:16]
    storage.insert_extra(
        source=REPO_PATH_SOURCE,
        kind=REPO_PATH_KIND,
        session_id=None,
        payload={"repo_id": repo_id, "path": path},
        extra_id=extra_id,
    )


def write_back_name(repo_path: str | Path, ep: EndpointRecord) -> bool:
    """Set the endpoint's name/description in the repo's telltale.yaml and lock it.
    Returns False when there is no manifest or it doesn't list the endpoint."""
    path = Path(repo_path) / MANIFEST_FILE
    try:
        manifest = load_manifest(path)
    except ManifestError as exc:
        log.warning("rename.write_back_skipped", path=str(path), reason=str(exc))
        return False
    entry = manifest.endpoint(ep.endpoint_id)
    if entry is None:
        log.warning("rename.endpoint_not_in_manifest", endpoint=ep.endpoint_id, path=str(path))
        return False
    entry.name = ep.name
    entry.description = ep.description
    entry.name_source = NameSource.HUMAN
    entry.name_locked = True
    entry.needs_review = False
    save_manifest(path, manifest)
    return True


def rename_endpoint(
    storage: DuckDBStorage, configured: dict[str, str], endpoint_id: str, body: EndpointUpdate
) -> tuple[EndpointRecord, bool] | None:
    ep = storage.get_endpoint(endpoint_id)
    if ep is None:
        return None
    updated = ep.model_copy(
        update={
            "name": body.name,
            "description": body.description if body.description is not None else ep.description,
            "name_source": NameSource.HUMAN,
            "name_locked": True,
            "named_at": datetime.now(UTC),
        }
    )
    with storage.transaction():
        storage.upsert_endpoint(updated)
        storage.record_rename(endpoint_id, ep.name, body.name, "human", None)
    written = False
    repo_path = repo_paths(storage, configured).get(ep.repo_id)
    if repo_path:
        written = write_back_name(repo_path, updated)
    return storage.get_endpoint(endpoint_id) or updated, written


@router.patch("/endpoints/{id}")
def patch_endpoint(request: Request, id: str, body: EndpointUpdate) -> dict[str, Any]:
    rt = runtime(request)
    result = rename_endpoint(rt.storage, rt.settings.server.repos, id, body)
    if result is None:
        raise not_found("endpoint", id)
    ep, _written = result
    return ep.model_dump(mode="json")
