"""Manifest writer and scan report (M07-T06).

``build_manifest`` turns named endpoints into a ``telltale.yaml`` model (default sensor
profile plus data-category extras), merged with the existing manifest so locked names,
comments, ``polling_tools`` and ``trusted_paths`` are kept; endpoints that disappeared are
kept with ``status: removed``. ``build_scan_report`` makes the ``ScanReport`` M09 stores.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from telltale_core.manifest import (
    Location,
    Manifest,
    ManifestEndpoint,
    SessionConfig,
    merge_names,
    profile_for,
    save_manifest,
)
from telltale_core.models import AgentReport, EndpointRecord, FilePatch, ScanReport, VerifyReport
from telltale_core.schema import EndpointStatus

MANIFEST_FILE = "telltale.yaml"


def manifest_endpoint(ep: dict[str, Any]) -> ManifestEndpoint:
    location = (
        None
        if ep["symbol"] == "<module>" and not ep["file"]
        else Location(file=ep["file"], symbol=ep["symbol"])
    )
    return ManifestEndpoint(
        id=ep["id"],
        name=ep["name"],
        description=ep.get("description") or "",
        position=ep["position"],
        kind=ep["kind"],
        location=location,
        layer=ep.get("layer"),
        data_categories=list(ep.get("data_categories") or []),
        sensors=profile_for(ep["kind"], ep["position"], ep.get("data_categories") or []),
        name_source=ep.get("name_source", "rule"),
        name_locked=bool(ep.get("name_locked")),
        name_model=ep.get("name_model"),
        name_prompt_version=ep.get("name_prompt_version"),
        name_confidence=ep.get("name_confidence"),
        needs_review=bool(ep.get("needs_review")),
        code_hash=ep.get("code_hash"),
        status=EndpointStatus.ACTIVE,
    )


def build_manifest(
    repo_id: str,
    session_source: str,
    endpoints: list[dict[str, Any]],
    existing: Manifest | None = None,
) -> Manifest:
    new_eps = [manifest_endpoint(ep) for ep in endpoints]
    seen = {e.id for e in new_eps}
    if existing is not None:
        for old in existing.endpoints:
            if old.id not in seen:
                new_eps.append(old.model_copy(update={"status": EndpointStatus.REMOVED}))
    manifest = Manifest(
        version=1,
        repo=repo_id,
        session=SessionConfig(source=session_source),
        endpoints=new_eps,
        polling_tools=list(existing.polling_tools) if existing else [],
        trusted_paths=list(existing.trusted_paths) if existing else [],
    )
    return merge_names(existing, manifest) if existing is not None else manifest


def write_manifest(repo_root: str | Path, manifest: Manifest) -> Path:
    path = Path(repo_root) / MANIFEST_FILE
    save_manifest(path, manifest)
    return path


def endpoint_record(ep: dict[str, Any], repo_id: str, scan_id: str) -> EndpointRecord:
    named_at = ep.get("named_at")
    return EndpointRecord(
        endpoint_id=ep["id"],
        repo_id=repo_id,
        name=ep["name"],
        description=ep.get("description") or "",
        position=ep["position"],
        kind=ep["kind"],
        file=ep["file"] or None,
        symbol=ep["symbol"],
        layer=ep.get("layer"),
        data_categories=list(ep.get("data_categories") or []),
        sensor_profile=profile_for(ep["kind"], ep["position"], ep.get("data_categories") or []),
        name_source=ep.get("name_source", "rule"),
        name_locked=bool(ep.get("name_locked")),
        name_confidence=ep.get("name_confidence"),
        name_model=ep.get("name_model"),
        code_hash=ep.get("code_hash"),
        first_seen_scan=scan_id if ep.get("status") == "new" else None,
        named_at=datetime.fromisoformat(named_at) if isinstance(named_at, str) else None,
    )


def build_scan_report(state: dict[str, Any], *, status: str = "succeeded") -> ScanReport:
    model = state.get("repo_model") or {}
    endpoints = state.get("named") or []
    reports = [AgentReport.model_validate(r) for r in state.get("agent_reports", [])]
    details = state.get("verify_details") or {}
    plan_gaps = list((state.get("plan") or {}).get("gaps", []))
    plan_gaps += [
        f"decorator on {x} left out after verify failed with it; capture it by hand"
        for x in (state.get("patch") or {}).get("excluded", [])
    ]
    return ScanReport(
        branch=state.get("branch"),
        coverage_before=details.get("coverage_before", state.get("coverage_before")),
        coverage_after=details.get("coverage_after", state.get("coverage_after")),
        patches=[FilePatch.model_validate(p) for p in state.get("patches") or []],
        verify=VerifyReport.model_validate(state["verify"]) if state.get("verify") else None,
        regression_alerts=list(state.get("regression_alerts") or []),
        scan_id=state["scan_id"],
        repo_id=state["repo_id"],
        commit_sha=state["commit_sha"],
        type=state.get("mode", "full"),
        status=status,  # type: ignore[arg-type]
        started_at=datetime.fromisoformat(state["started_at"]),
        finished_at=datetime.now(UTC),
        endpoints=[endpoint_record(ep, state["repo_id"], state["scan_id"]) for ep in endpoints],
        gaps=list(dict.fromkeys([*model.get("gaps", []), *plan_gaps])),
        agent_reports=reports,
        tokens_in=sum(r.tokens_in for r in reports),
        tokens_out=sum(r.tokens_out for r in reports),
        cost_usd=round(sum(r.cost_usd for r in reports), 6),
    )
