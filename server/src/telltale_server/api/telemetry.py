"""Run telemetry for the Sensor monitor page (D01-T03): one read-only rollup over a set of
sessions (a demo run job's sessions), so the page's KPIs and charts come from one request.

Everything here is derived from M03 storage (spans, findings, readings, sessions); nothing is
written. Exact tokens and the D-16/D-18 estimate stay separate (the estimate is a lower bound
and never priced). Call → alert latency is not here: storage stamps a finding with its event's
time, so the page measures it live (span time → ``finding.new`` arriving on the SSE stream).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from telltale_server.api.read import COUNTED, estimated_tokens

SEVERITIES = ("high", "medium", "low", "info")
# Event types read into the agent (inlets) vs actions it takes (outlets), used when a span has
# no named endpoint. Matches the scanner's positions for named endpoints.
INLET_EVENTS = {"tool_result", "file_read", "user_input"}
ACTIVITY_BUCKETS = 30
MAX_TOKEN_STEPS = 300
MAX_FINDINGS = 500


def _ts(value: Any) -> float | None:
    return value.timestamp() if isinstance(value, datetime) else None


def _in(column: str, n: int) -> str:
    return f"{column} IN ({', '.join('?' * n)})"


def job_sessions(st: Any, job_id: str, result: dict[str, Any] | None) -> list[str]:
    """A run job's sessions: the finished run's list, else (still running) every session whose
    id ends with the job's suffix (server M13-D4: ``-<last 6 of the job id>``)."""
    run = (result or {}).get("run") or {}
    listed = [s for s in run.get("sessions") or [] if isinstance(s, str)]
    if listed:
        return listed
    suffix = f"-{job_id[-6:]}"
    rows = st.query(
        "SELECT DISTINCT session_id FROM spans WHERE ends_with(session_id, ?) ORDER BY 1",
        [suffix],
    )
    return [r["session_id"] for r in rows]


def telemetry(st: Any, sessions: list[str]) -> dict[str, Any]:
    """KPIs and chart series over ``sessions`` (empty list → zeros and empty series)."""
    out: dict[str, Any] = {
        "sessions": sessions,
        "events": 0,
        "findings": 0,
        "needs_review": 0,
        "by_severity": dict.fromkeys(SEVERITIES, 0),
        "by_sensor_severity": [],
        "attention_ratio": None,
        "tokens": {
            "input": 0,
            "output": 0,
            "cache": 0,
            "estimated": 0,
            "cost_usd": None,
            "reported_cost_usd": None,
        },
        "started_at": None,
        "timeline": [],
        "activity": [],
        "bucket_s": None,
        "token_steps": [],
    }
    if not sessions:
        return out
    n = len(sessions)
    sp_in = _in("sp.session_id", n)

    spans = st.query(
        "SELECT sp.span_id, sp.event_type, sp.started_at, sp.input_tokens, sp.output_tokens, "
        "sp.model, e.position FROM spans sp LEFT JOIN endpoints e ON e.endpoint_id = "
        f"sp.endpoint_id WHERE {sp_in} ORDER BY sp.started_at, sp.span_id",
        sessions,
    )
    out["events"] = len(spans)
    t0 = _ts(spans[0]["started_at"]) if spans else None
    out["started_at"] = spans[0]["started_at"].isoformat().replace("+00:00", "Z") if spans else None

    findings = st.query(
        "SELECT f.finding_id, f.sensor, f.severity, f.state, f.created_at, f.endpoint_id, "
        "sp.started_at AS span_at FROM findings f LEFT JOIN readings r ON r.reading_id = "
        f"f.first_reading LEFT JOIN spans sp ON sp.span_id = r.span_id WHERE "
        f"{_in('f.session_id', n)} ORDER BY f.created_at, f.finding_id",
        sessions,
    )
    out["findings"] = len(findings)
    out["needs_review"] = sum(1 for f in findings if f["state"] == "needs_review")
    grid: dict[str, dict[str, int]] = {}
    timeline = []
    for f in findings:
        sev = f["severity"] if f["severity"] in SEVERITIES else "info"
        out["by_severity"][sev] += 1
        grid.setdefault(f["sensor"], dict.fromkeys(SEVERITIES, 0))[sev] += 1
        span_at = _ts(f["span_at"])
        at = span_at if span_at is not None else _ts(f["created_at"])
        if len(timeline) < MAX_FINDINGS:
            timeline.append(
                {
                    "finding_id": f["finding_id"],
                    "sensor": f["sensor"],
                    "severity": sev,
                    "t_s": round(max(0.0, at - t0), 3) if at is not None and t0 else 0.0,
                }
            )
    out["timeline"] = timeline
    out["by_sensor_severity"] = [{"sensor": s, **grid[s]} for s in sorted(grid)]
    if out["needs_review"]:
        out["attention_ratio"] = round(out["events"] / out["needs_review"], 2)

    # inlet / outlet activity over time, in equal buckets from the first span to the last
    if spans and t0 is not None:
        t_end = _ts(spans[-1]["started_at"]) or t0
        span_s = max(t_end - t0, 1e-3)
        bucket = span_s / ACTIVITY_BUCKETS
        buckets = [
            {"t_s": round(i * bucket, 3), "inlet": 0, "outlet": 0} for i in range(ACTIVITY_BUCKETS)
        ]
        for s in spans:
            t = (_ts(s["started_at"]) or t0) - t0
            i = min(ACTIVITY_BUCKETS - 1, int(t / bucket))
            pos = s["position"] or ("inlet" if s["event_type"] in INLET_EVENTS else "outlet")
            buckets[i]["inlet" if pos == "inlet" else "outlet"] += 1
        out["activity"] = buckets
        out["bucket_s"] = round(bucket, 3)

    # tokens: exact (reported), estimated (lower bound, never priced), cost
    tok = st.query(
        "SELECT coalesce(sum(input_tokens), 0) AS i, coalesce(sum(output_tokens), 0) AS o, "
        "coalesce(sum(cache_tokens), 0) AS c, sum(cost_usd) AS cost, "
        f"sum(reported_cost_usd) AS reported FROM sessions WHERE {_in('session_id', n)}",
        sessions,
    )[0]
    est = estimated_tokens(st, None, sp_in, sessions)
    out["tokens"] = {
        "input": int(tok["i"]),
        "output": int(tok["o"]),
        "cache": int(tok["c"]),
        "estimated": int(est.get(None, 0)),
        "cost_usd": round(float(tok["cost"]), 6) if tok["cost"] is not None else None,
        "reported_cost_usd": round(float(tok["reported"]), 6)
        if tok["reported"] is not None
        else None,
    }

    # tokens per model call, in order (exact where reported, else the estimate)
    steps = st.query(
        "SELECT sp.span_id, sp.model, sp.input_tokens, sp.output_tokens, est.v AS estimated "
        "FROM spans sp LEFT JOIN (SELECT span_id, arg_max(value, created_at) AS v FROM readings "
        "WHERE label = 'tokens.estimated' GROUP BY span_id) est ON est.span_id = sp.span_id "
        f"WHERE {sp_in} AND sp.event_type = 'llm_call' AND {COUNTED} "
        f"ORDER BY sp.started_at, sp.span_id LIMIT {MAX_TOKEN_STEPS}",
        sessions,
    )
    out["token_steps"] = [
        {
            "step": i + 1,
            "model": s["model"],
            "input": int(s["input_tokens"] or 0),
            "output": int(s["output_tokens"] or 0),
            "estimated": int(round(float(s["estimated"]))) if s["estimated"] is not None else 0,
        }
        for i, s in enumerate(steps)
    ]
    return out
