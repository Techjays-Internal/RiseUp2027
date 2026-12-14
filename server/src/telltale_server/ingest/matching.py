"""Proxy (L0) <-> SDK span matching, bypass detection and coverage (M03-T04).

Every proxy span is matched to at most one SDK LLM-call span and vice versa:

1. same trace ID (nearest in time first);
2. else same session and model within ``ingest.match_window_s`` (nearest first; more than
   one candidate is logged as ambiguous).

Matching is recomputed for every session/trace a batch touches, so a proxy span that
arrives before its SDK span is matched when the SDK span arrives. Unmatched proxy spans
are calls that bypassed the SDK: they are counted as ``bypass`` unfitted events per
(repo, model). Coverage per repo = matched / all proxy spans, stored per time window.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import structlog

from telltale_server.storage.duckdb_store import DuckDBStorage

log = structlog.get_logger(__name__)


def norm_model(model: str | None) -> str | None:
    if not model:
        return None
    name = model.strip().lower()
    return name.split("/", 1)[1] if "/" in name else name


@dataclass
class BypassChange:
    event_id: str
    repo_id: str | None
    model: str | None
    occurrences: int
    created: bool


def _dt(a: datetime, b: datetime) -> float:
    return abs((a - b).total_seconds())


def match_spans(
    proxies: list[dict[str, Any]], sdks: list[dict[str, Any]], window_s: float
) -> dict[str, dict[str, Any]]:
    """Pure matching: ``{proxy_span_id: {sdk_span_id, method, ambiguous}}`` for every proxy."""
    result: dict[str, dict[str, Any]] = {
        p["span_id"]: {"sdk_span_id": None, "method": None, "ambiguous": False} for p in proxies
    }
    used: set[str] = set()

    # Pass 1: shared trace ID.
    pairs = [
        (_dt(p["started_at"], s["started_at"]), p["span_id"], s["span_id"])
        for p in proxies
        for s in sdks
        if p["trace_id"] == s["trace_id"]
    ]
    for _, pid, sid in sorted(pairs):
        if result[pid]["sdk_span_id"] is None and sid not in used:
            result[pid].update(sdk_span_id=sid, method="trace")
            used.add(sid)

    # Pass 2: same session + model within the window.
    left = [p for p in proxies if result[p["span_id"]]["sdk_span_id"] is None]
    pairs = []
    candidates: dict[str, int] = {}
    for p in left:
        for s in sdks:
            if s["span_id"] in used or s["session_id"] != p["session_id"]:
                continue
            if norm_model(s["model"]) != norm_model(p["model"]):
                continue
            dt = _dt(p["started_at"], s["started_at"])
            if dt <= window_s:
                pairs.append((dt, p["span_id"], s["span_id"]))
                candidates[p["span_id"]] = candidates.get(p["span_id"], 0) + 1
    for _, pid, sid in sorted(pairs):
        if result[pid]["sdk_span_id"] is None and sid not in used:
            ambiguous = candidates[pid] > 1
            result[pid].update(sdk_span_id=sid, method="window", ambiguous=ambiguous)
            used.add(sid)
            if ambiguous:
                log.warning(
                    "match.ambiguous",
                    proxy_span_id=pid,
                    chosen=sid,
                    candidates=candidates[pid],
                    rule="nearest in time",
                )
    return result


def reconcile(
    storage: DuckDBStorage,
    session_ids: Iterable[str],
    trace_ids: Iterable[str],
    *,
    window_s: float,
    coverage_window_s: int,
) -> tuple[list[BypassChange], set[str]]:
    """Re-match proxy spans in the touched sessions/traces and update bypass events and
    coverage. Call inside the ingest write transaction. Returns (bypass changes, sessions
    whose rollups may have changed)."""
    rows = storage.spans_for_matching(session_ids, trace_ids)
    proxies = [r for r in rows if r["capture_layer"] == "L0"]
    if not proxies:
        return [], set()
    sdks = [r for r in rows if r["capture_layer"] != "L0"]
    matches = match_spans(proxies, sdks, window_s)
    sdk_by_id = {s["span_id"]: s for s in sdks}

    previous = {r["proxy_span_id"]: r for r in storage.proxy_matches_for(matches)}
    affected_keys: set[tuple[str | None, str | None]] = {
        (r["repo_id"], r["model"]) for r in previous.values()
    }
    session_repo: dict[str, str | None] = {}
    out_rows = []
    for p in proxies:
        m = matches[p["span_id"]]
        sid = p["session_id"]
        if sid not in session_repo:
            sess = storage.get_session(sid)
            session_repo[sid] = sess.repo_id if sess else None
        sdk = sdk_by_id.get(m["sdk_span_id"]) if m["sdk_span_id"] else None
        repo = (sdk or {}).get("repo_id") or session_repo[sid]
        model = norm_model(p["model"])
        affected_keys.add((repo, model))
        out_rows.append(
            {
                "proxy_span_id": p["span_id"],
                "sdk_span_id": m["sdk_span_id"],
                "method": m["method"],
                "ambiguous": m["ambiguous"],
                "repo_id": repo,
                "session_id": sid,
                "model": model,
                "started_at": p["started_at"],
            }
        )
    storage.replace_proxy_matches(out_rows)

    changes: list[BypassChange] = []
    groups = storage.unmatched_proxy_groups()
    for repo, model in sorted(affected_keys, key=lambda k: (k[0] or "", k[1] or "")):
        g = groups.get((repo, model))
        event_id, created = storage.set_bypass_event(
            event_key=f"bypass|{repo or 'unknown'}|{model or 'unknown'}",
            repo_id=repo,
            model=model,
            occurrences=g["n"] if g else 0,
            session_id=g["session_id"] if g else None,
            first_span_id=g["first_span_id"] if g else None,
            last_span_id=g["last_span_id"] if g else None,
            first_seen=g["first_seen"] if g else None,
            last_seen=g["last_seen"] if g else None,
        )
        if event_id:
            changes.append(BypassChange(event_id, repo, model, g["n"] if g else 0, created))
    storage.refresh_coverage(coverage_window_s, {k[0] for k in affected_keys})
    return changes, {p["session_id"] for p in proxies}
