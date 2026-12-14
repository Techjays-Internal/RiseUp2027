"""Read APIs (M09-T02): overview, findings, sessions, span tree, payloads, endpoints, tokens.

M13 additions (M10 contract requests): R5 ``GET /api/sessions/{id}``; R7 runtime-seen
unfitted pipes listed by ``/api/endpoints``; R8 D-16/D-18 ``estimated_tokens`` (lower bound for
calls with no reported usage, from the token counter's ``tokens.estimated`` readings; never
priced, never added to the exact counts) on sessions, token rollups and the overview.

Routes are plain ``def`` (FastAPI runs them in its thread pool; storage reads use per-thread
cursors). List views carry no payload content; payloads appear only on detail endpoints and
are always redacted.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Query, Request

from telltale_core.models import EndpointStatus, FindingState, Severity, SpanRecord
from telltale_server.api.errors import not_found
from telltale_server.api.views import (
    FINDING_ORDER,
    payload_view,
    runtime_name,
    span_from_row,
    span_view,
)
from telltale_server.app.runtime import Runtime

router = APIRouter(prefix="/api")
RECENT_ORDER = "coalesce(f.updated_at, f.created_at) DESC, f.finding_id"

SESSION_FIELDS = (
    "session_id",
    "source",
    "repo_id",
    "agent",
    "started_at",
    "ended_at",
    "calls",
    "input_tokens",
    "output_tokens",
    "cache_tokens",
    "cost_usd",
)
# Spans counted in token/cost rollups: same rule as session rollups (M03-D7).
COUNTED = (
    "sp.event_type <> 'handoff' AND NOT EXISTS (SELECT 1 FROM proxy_matches pm "
    "WHERE pm.proxy_span_id = sp.span_id AND pm.sdk_span_id IS NOT NULL)"
)
# R8: one estimate per span (the newest reading wins if a span was estimated twice, e.g. the
# opt-in Anthropic count replacing the tokenizer count).
ESTIMATED_LABEL = "tokens.estimated"
ESTIMATES = (
    "(SELECT span_id, arg_max(value, created_at) AS v FROM readings "
    f"WHERE label = '{ESTIMATED_LABEL}' GROUP BY span_id)"
)


def runtime(request: Request) -> Runtime:
    return request.app.state.rt


def _iso(value: Any) -> Any:
    return value.isoformat().replace("+00:00", "Z") if isinstance(value, datetime) else value


def estimated_tokens(
    st: Any, group: str | None = None, where: str = "", params: list[Any] | None = None
) -> dict[Any, int]:
    """R8: sum of per-span estimated tokens over counted spans, by ``group`` (a ``sp.`` column)
    or in total (key ``None``)."""
    key = f"{group}" if group else "NULL"
    cond = f"{COUNTED}{f' AND {where}' if where else ''}"
    rows = st.query(
        f"SELECT {key} AS key, coalesce(sum(est.v), 0) AS n FROM spans sp JOIN {ESTIMATES} est "
        f"ON est.span_id = sp.span_id WHERE {cond} GROUP BY ALL",
        params or [],
    )
    return {r["key"]: int(round(float(r["n"] or 0))) for r in rows}


# --- health / overview ------------------------------------------------------------------


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    rt = runtime(request)
    decision = "unavailable"
    if rt.decide is not None:
        decision = "fallback"
        try:
            url = rt.settings.models.decision.url.rstrip("/") + "/v1/health"
            if httpx.get(url, timeout=0.5).status_code == 200:
                decision = "ok"
        except httpx.HTTPError:
            pass
    status = "ok" if rt.pipeline.workers > 0 or rt.settings.server.workers == 0 else "degraded"
    return {
        "status": status,
        "version": request.app.version,
        "sensors": sorted(rt.engine.sensors),
        "decision_model": decision,
    }


@router.get("/overview")
def overview(request: Request) -> dict[str, Any]:
    st = runtime(request).storage
    events = int(st.query("SELECT count(*) AS n FROM spans")[0]["n"])
    f = st.query(
        "SELECT count(*) FILTER (WHERE state = 'needs_review') AS needs_review, "
        "count(*) FILTER (WHERE state IN ('needs_review', 'suspicious')) AS open FROM findings"
    )[0]
    tok = st.query(
        "SELECT coalesce(sum(input_tokens), 0) AS i, coalesce(sum(output_tokens), 0) AS o, "
        "coalesce(sum(cache_tokens), 0) AS c, sum(cost_usd) AS cost FROM sessions"
    )[0]
    cov = st.query("SELECT count(*) AS n, count(sdk_span_id) AS m FROM proxy_matches")[0]
    by_sensor = st.query(
        "SELECT sensor, count(*) AS n FROM findings WHERE state IN ('needs_review', "
        "'suspicious') GROUP BY sensor ORDER BY sensor"
    )
    needs = int(f["needs_review"] or 0)
    return {
        "coverage": (cov["m"] / cov["n"]) if cov["n"] else None,
        "events_captured": events,
        "needs_review": needs,
        "findings_open": int(f["open"] or 0),
        "input_tokens": int(tok["i"]),
        "output_tokens": int(tok["o"]),
        "cache_tokens": int(tok["c"]),
        "cost_usd": round(float(tok["cost"]), 6) if tok["cost"] is not None else None,
        "findings_by_sensor": {r["sensor"]: int(r["n"]) for r in by_sensor},
        "attention_ratio": round(events / needs, 2) if needs else None,
        "estimated_tokens": estimated_tokens(st).get(None, 0),
    }


# --- findings ---------------------------------------------------------------------------


@router.get("/findings")
def list_findings(
    request: Request,
    state: FindingState | None = None,
    sensor: str | None = None,
    session: str | None = None,
    severity: Severity | None = None,
    q: str | None = Query(None, max_length=200),
    sort: Literal["rank", "recent"] = "rank",
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    rt = runtime(request)
    conds, params = [], []
    for col, value in (("state", state), ("sensor", sensor), ("session_id", session)):
        if value is not None:
            conds.append(f"f.{col} = ?")
            params.append(str(value))
    if severity is not None:
        conds.append("f.severity = ?")
        params.append(str(severity))
    if q:
        conds.append(
            "(f.label ILIKE ? OR f.sensor ILIKE ? OR f.finding_id ILIKE ? OR "
            "CAST(f.text_json AS VARCHAR) ILIKE ?)"
        )
        params += [f"%{q}%"] * 4
    where = f"WHERE {' AND '.join(conds)}" if conds else ""
    total = int(rt.storage.query(f"SELECT count(*) AS n FROM findings f {where}", params)[0]["n"])
    rows = rt.storage.query(
        f"SELECT f.finding_id FROM findings f {where} ORDER BY "
        f"{FINDING_ORDER if sort == 'rank' else RECENT_ORDER} LIMIT ? OFFSET ?",
        [*params, limit, offset],
    )
    findings = [rt.storage.get_finding(r["finding_id"]) for r in rows]
    items = rt.views.finding_summaries([f for f in findings if f is not None])
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/findings/{id}")
def get_finding(request: Request, id: str) -> dict[str, Any]:
    rt = runtime(request)
    finding = rt.storage.get_finding(id)
    if finding is None:
        raise not_found("finding", id)
    return rt.views.finding_detail(finding)


# --- sessions and spans -----------------------------------------------------------------


SESSION_SELECT = (
    "SELECT s.*, (SELECT count(*) FROM findings f WHERE f.session_id = s.session_id) "
    "AS findings, EXISTS (SELECT 1 FROM spans sp WHERE sp.session_id = s.session_id AND "
    "json_extract_string(sp.attributes, '$.\"telltale.replay\"') IN ('true', '1')) "
    "AS replay FROM sessions s"
)


def _session_item(r: dict[str, Any], estimated: dict[Any, int]) -> dict[str, Any]:
    item = {k: _iso(r[k]) for k in SESSION_FIELDS}
    for k in ("calls", "input_tokens", "output_tokens", "cache_tokens"):
        item[k] = int(item[k] or 0)
    item["findings"] = int(r["findings"])
    item["replay"] = bool(r["replay"])
    item["estimated_tokens"] = estimated.get(r["session_id"], 0)
    return item


@router.get("/sessions")
def list_sessions(
    request: Request,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    st = runtime(request).storage
    total = int(st.query("SELECT count(*) AS n FROM sessions")[0]["n"])
    rows = st.query(
        f"{SESSION_SELECT} ORDER BY s.started_at DESC, s.session_id LIMIT ? OFFSET ?",
        [limit, offset],
    )
    ids = [r["session_id"] for r in rows]
    estimated = (
        estimated_tokens(
            st, "sp.session_id", f"sp.session_id IN ({', '.join('?' for _ in ids)})", ids
        )
        if ids
        else {}
    )
    items = [_session_item(r, estimated) for r in rows]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/sessions/{id}")
def get_session(request: Request, id: str) -> dict[str, Any]:
    """R5: one session's summary, its findings by sensor and the cost it reported itself."""
    st = runtime(request).storage
    rows = st.query(f"{SESSION_SELECT} WHERE s.session_id = ?", [id])
    if not rows:
        raise not_found("session", id)
    r = rows[0]
    item = _session_item(r, estimated_tokens(st, "sp.session_id", "sp.session_id = ?", [id]))
    by_sensor = st.query(
        "SELECT sensor, count(*) AS n, count(*) FILTER (WHERE state = 'needs_review') AS nr "
        "FROM findings WHERE session_id = ? GROUP BY sensor ORDER BY sensor",
        [id],
    )
    item["findings_by_sensor"] = {b["sensor"]: int(b["n"]) for b in by_sensor}
    item["needs_review"] = sum(int(b["nr"]) for b in by_sensor)
    reported = r.get("reported_cost_usd")
    item["reported_cost_usd"] = round(float(reported), 6) if reported is not None else None
    return item


def build_tree(
    spans: list[SpanRecord], names: dict[str, str | None], findings: dict[str, list[str]]
) -> list[dict[str, Any]]:
    """Nest spans by ``parent_span_id``; spans whose parent isn't in the session are roots.
    Children are ordered by start time."""
    ids = {s.span_id for s in spans}
    nodes: dict[str, dict[str, Any]] = {}
    for s in spans:
        node = span_view(s, names.get(s.span_id))
        node["findings"] = findings.get(s.span_id, [])
        node["children"] = []
        nodes[s.span_id] = node
    roots: list[dict[str, Any]] = []
    for s in sorted(spans, key=lambda x: (x.started_at, x.span_id)):
        parent = s.parent_span_id
        if parent and parent in ids and parent != s.span_id:
            nodes[parent]["children"].append(nodes[s.span_id])
        else:
            roots.append(nodes[s.span_id])
    return roots


@router.get("/sessions/{id}/spans")
def session_spans(request: Request, id: str) -> dict[str, Any]:
    rt = runtime(request)
    if rt.storage.get_session(id) is None:
        raise not_found("session", id)
    spans = rt.storage.session_spans(id)
    endpoints = rt.views.endpoints_by_id(s.endpoint_id for s in spans)
    names = {s.span_id: runtime_name(s, endpoints.get(s.endpoint_id or "")) for s in spans}
    return {
        "session_id": id,
        "roots": build_tree(spans, names, rt.views.span_findings(id)),
    }


@router.get("/spans/{id}/payload")
def span_payload(request: Request, id: str) -> dict[str, Any]:
    st = runtime(request).storage
    span = st.get_span(id)
    if span is None:
        raise not_found("span", id)
    payload = st.get_payload(span.payload_hash) if span.payload_hash else None
    if payload is None:
        raise not_found("payload for span", id)
    return payload_view(payload) or {}


# --- endpoints and tokens ---------------------------------------------------------------


def unfitted_endpoints(st: Any, repo: str | None = None) -> list[dict[str, Any]]:
    """R7: open unfitted pipes seen at runtime, shaped as ``Endpoint`` rows (status
    ``unfitted``, ``endpoint_id`` = the unfitted event id ``uf_…``, ``name_source: runtime``)."""
    where, params = "WHERE status = 'open'", []
    if repo is not None:
        where += " AND repo_id = ?"
        params.append(repo)
    rows = st.query(
        "SELECT event_id, kind, repo_id, session_id, model, frame_file, frame_function, "
        f"frame_line, occurrences, last_seen FROM unfitted_events {where} "
        "ORDER BY last_seen DESC, event_id",
        params,
    )
    out = []
    for r in rows:
        if r["kind"] == "frame" and r["frame_function"]:
            what = str(r["frame_function"])
            where_ = f"{r['frame_file']}:{r['frame_line']}" if r["frame_line"] else r["frame_file"]
            desc = f"Model call from {what} ({where_}) with no Telltale endpoint"
        else:
            what = str(r["model"] or "unknown model")
            desc = (
                f"Model calls to {what} seen by the proxy with no matching SDK span"
                if r["kind"] == "bypass"
                else f"Unfitted {what} call with no code frame recorded"
            )
        out.append(
            {
                "endpoint_id": r["event_id"],
                "repo_id": r["repo_id"] or "unknown",
                "name": f"unfitted › {what}"[:120],
                "description": desc,
                "position": "outlet",
                "kind": "llm",
                "file": r["frame_file"],
                "symbol": r["frame_function"] or r["model"],
                "layer": "L0" if r["kind"] == "bypass" else None,
                "data_categories": [],
                "sensor_profile": [],
                "name_source": "runtime",
                "name_locked": False,
                "name_confidence": None,
                "name_model": None,
                "code_hash": None,
                "status": "unfitted",
                "first_seen_scan": None,
                "named_at": None,
                "calls": int(r["occurrences"] or 0),
                "unfitted": {
                    "kind": r["kind"],
                    "occurrences": int(r["occurrences"] or 0),
                    "last_seen": _iso(r["last_seen"]),
                    "session_id": r["session_id"],
                    "model": r["model"],
                    "line": r["frame_line"],
                },
            }
        )
    return out


@router.get("/endpoints")
def list_endpoints(
    request: Request, repo: str | None = None, status: EndpointStatus | None = None
) -> list[dict[str, Any]]:
    st = runtime(request).storage
    eps = st.list_endpoints(repo)
    if status is not None:
        eps = [e for e in eps if e.status == status]
    out = [e.model_dump(mode="json") for e in eps]
    if status in (None, EndpointStatus.UNFITTED):
        out += unfitted_endpoints(st, repo)
    return out


@router.get("/tokens")
def tokens(
    request: Request,
    group_by: Literal["session", "endpoint", "model"],
    since: datetime | None = None,
    until: datetime | None = None,
) -> list[dict[str, Any]]:
    rt = runtime(request)
    col = {"session": "sp.session_id", "endpoint": "sp.endpoint_id", "model": "sp.model"}[group_by]
    conds, params = [COUNTED, f"{col} IS NOT NULL"], []
    if since is not None:
        conds.append("sp.started_at >= ?")
        params.append(since)
    if until is not None:
        conds.append("sp.started_at < ?")
        params.append(until)
    cost = "sum(sp.cost_usd)"
    join = ""
    if group_by == "session":
        join = "LEFT JOIN sessions se ON se.session_id = sp.session_id"
        cost = "coalesce(any_value(se.reported_cost_usd), sum(sp.cost_usd))"
    rows = rt.storage.query(
        f"SELECT {col} AS key, count(*) AS calls, coalesce(sum(sp.input_tokens), 0) AS i, "
        "coalesce(sum(sp.output_tokens), 0) AS o, coalesce(sum(coalesce(sp.cache_read, 0) + "
        f"coalesce(sp.cache_write, 0)), 0) AS c, {cost} AS cost, any_value(sp.span_id) AS sample "
        f"FROM spans sp {join} WHERE {' AND '.join(conds)} GROUP BY {col} "
        "ORDER BY i + o + c DESC, key",
        params,
    )
    estimated = estimated_tokens(rt.storage, col, " AND ".join(conds[1:]), params)
    labels: dict[str, str | None] = {}
    if group_by == "endpoint":
        endpoints = rt.views.endpoints_by_id(r["key"] for r in rows)
        samples = rt.views.spans_by_id(r["sample"] for r in rows)
        for r in rows:
            labels[r["key"]] = runtime_name(samples.get(r["sample"]), endpoints.get(r["key"]))
    return [
        {
            "group_by": group_by,
            "key": str(r["key"]),
            "label": labels.get(r["key"]),
            "calls": int(r["calls"]),
            "input_tokens": int(r["i"]),
            "output_tokens": int(r["o"]),
            "cache_tokens": int(r["c"]),
            "cost_usd": round(float(r["cost"]), 6) if r["cost"] is not None else None,
            "estimated_tokens": estimated.get(r["key"], 0),
        }
        for r in rows
    ]


__all__ = ["build_tree", "estimated_tokens", "router", "span_from_row", "unfitted_endpoints"]
