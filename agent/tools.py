"""The four Week 1 tools. Framework-agnostic: plain functions plus pydantic argument models.

Every tool is read-only, takes structured filters (never free SQL), caps its output, and returns
`{"error": ..., "hint": ...}` instead of raising, so the model can recover.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any, Callable

from pydantic import BaseModel, Field, ValidationError

from agent.decoding import decode_payload as _decode
from agent.signatures import RULES, match_row
from agent.store import LogStore, parse_time

MAX_ROWS = 50
MAX_FIELD = 512


def _t(s: str | None, n: int = MAX_FIELD) -> str | None:
    return None if s is None else (s if len(s) <= n else s[:n] + f"...[+{len(s) - n} chars]")


# ---- argument models (these become the JSON schemas the model sees) -----------------------

class LogStatsArgs(BaseModel):
    start: str | None = Field(None, description="ISO-8601 start, inside the investigation window. Default: window start.")
    end: str | None = Field(None, description="ISO-8601 end. Default: window end.")
    top_n: int = Field(10, ge=1, le=25, description="How many top entries per list (max 25).")


class QueryLogsArgs(BaseModel):
    ip: str | None = Field(None, description="Exact source IP.")
    path_contains: str | None = Field(None, description="Case-insensitive substring of the raw request path.")
    status: int | None = Field(None, description="Exact HTTP status code.")
    method: str | None = Field(None, description="HTTP method, e.g. GET.")
    start: str | None = Field(None, description="ISO-8601 start.")
    end: str | None = Field(None, description="ISO-8601 end.")
    limit: int = Field(20, description=f"Rows to return, 1 to {MAX_ROWS}.")
    offset: int = Field(0, ge=0, description="Skip this many matching rows (paging).")


class DecodePayloadArgs(BaseModel):
    payload: str = Field(..., min_length=1, max_length=4000, description="Raw path, parameter or body text to decode.")


class MatchSignaturesArgs(BaseModel):
    ip: str | None = Field(None, description="Only scan requests from this IP.")
    start: str | None = None
    end: str | None = None
    request_ids: list[str] | None = Field(None, max_length=MAX_ROWS, description="Only scan these request IDs.")
    max_samples: int = Field(8, ge=1, le=10, description="Sample hits to return (max 10).")


# ---- the toolbox --------------------------------------------------------------------------

class ToolBox:
    def __init__(self, store: LogStore, period_start: datetime, period_end: datetime):
        self.store, self.p0, self.p1 = store, period_start, period_end
        self.registry: dict[str, tuple[str, type[BaseModel], Callable[[Any], dict]]] = {
            "log_stats": (
                "Summarise the window: request volume and peak rate, top source IPs (with 4xx error "
                "counts and distinct paths), top paths, status codes, methods, user agents. Start here.",
                LogStatsArgs, self._log_stats),
            "query_logs": (
                f"Fetch raw request rows matching filters (ip, path substring, status, method, time). "
                f"At most {MAX_ROWS} rows per call; page with offset. Use after log_stats to drill into an IP or path.",
                QueryLogsArgs, self._query_logs),
            "decode_payload": (
                "Decode an obfuscated payload: URL, double-URL, unicode, hex, HTML-entity, base64. "
                "Returns each layer so you can read what is really being sent.",
                DecodePayloadArgs, self._decode),
            "match_signatures": (
                "Run Sherlog's attack rules (SQLi, XSS, traversal, scanners, shell metacharacters) over the "
                "window or a filtered slice, after decoding. Returns per-rule and per-IP counts and sample "
                "hits. A hit is a lead, not proof: check context (a blog search for 'union select' also matches).",
                MatchSignaturesArgs, self._match),
        }

    # -- public API -------------------------------------------------------------------------
    def schemas(self) -> list[dict]:
        """OpenAI-style function schemas (what LiteLLM expects)."""
        return [{"type": "function", "function": {
            "name": n, "description": d, "parameters": _clean(m.model_json_schema())}}
            for n, (d, m, _) in self.registry.items()]

    def call(self, name: str, arguments: dict | str | None) -> dict:
        if name not in self.registry:
            return {"error": f"unknown tool '{name}'", "hint": f"available: {sorted(self.registry)}"}
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments or "{}")
            except json.JSONDecodeError as e:
                return {"error": f"arguments are not valid JSON: {e.msg}", "hint": "send a JSON object"}
        _, model, fn = self.registry[name]
        try:
            args = model(**(arguments or {}))
        except ValidationError as e:
            first = e.errors()[0]
            return {"error": f"invalid argument '{'.'.join(map(str, first['loc']))}': {first['msg']}",
                    "hint": "check the tool schema; use log_stats first if unsure what to filter on"}
        try:
            return fn(args)
        except ValueError as e:
            return {"error": str(e), "hint": "check argument values"}
        except Exception as e:  # a broken tool must not crash the run
            return {"error": f"tool failed: {type(e).__name__}", "hint": "retry with different arguments or another tool"}

    # -- helpers ----------------------------------------------------------------------------
    def _bounds(self, start: str | None, end: str | None) -> tuple[datetime, datetime]:
        try:
            s, e = parse_time(start) or self.p0, parse_time(end) or self.p1
        except ValueError:
            raise ValueError("start/end must be ISO-8601 timestamps, e.g. 2020-07-18T10:00:00Z") from None
        if s > e:
            raise ValueError("start is after end")
        return s, e

    # -- tools ------------------------------------------------------------------------------
    def _log_stats(self, a: LogStatsArgs) -> dict:
        s, e = self._bounds(a.start, a.end)
        w, p = "ts >= ? AND ts <= ?", [s, e]
        total, t0, t1 = self.store.one(f"SELECT count(*), min(ts), max(ts) FROM requests WHERE {w}", p)
        if total == 0:
            return {"total_requests": 0, "note": "no requests in this window"}
        malformed = self.store.one(
            f"SELECT count(*) FROM requests WHERE {w} AND (path IS NULL OR method IS NULL OR src_ip IS NULL)", p)[0]
        per_min = self.store.rows(f"SELECT date_trunc('minute', ts) m, count(*) c FROM requests WHERE {w} GROUP BY m ORDER BY c DESC", p)
        n = a.top_n
        ips = self.store.columns(
            f"""SELECT src_ip AS ip, count(*) AS requests, count(*) FILTER (WHERE status >= 400) AS errors_4xx5xx,
                       count(DISTINCT path) AS distinct_paths, min(ts) AS first_seen, max(ts) AS last_seen
                FROM requests WHERE {w} AND src_ip IS NOT NULL GROUP BY src_ip ORDER BY requests DESC LIMIT {n}""", p)
        err_ips = self.store.columns(
            f"""SELECT src_ip AS ip, count(*) FILTER (WHERE status >= 400) AS errors_4xx5xx, count(*) AS requests
                FROM requests WHERE {w} AND src_ip IS NOT NULL GROUP BY src_ip
                HAVING count(*) FILTER (WHERE status >= 400) > 0 ORDER BY errors_4xx5xx DESC LIMIT {n}""", p)
        for row in ips:
            row["first_seen"], row["last_seen"] = row["first_seen"].isoformat(), row["last_seen"].isoformat()
        return {
            "total_requests": total, "malformed_rows": malformed,
            "time_range": [t0.isoformat(), t1.isoformat()],
            "requests_per_minute": {"peak": {"minute": per_min[0][0].isoformat(), "count": per_min[0][1]},
                                    "mean": round(total / max(len(per_min), 1), 1)},
            "distinct_ips": self.store.one(f"SELECT count(DISTINCT src_ip) FROM requests WHERE {w}", p)[0],
            "top_ips": ips, "top_error_ips": err_ips,
            "top_paths": [{"path": _t(r[0], 120), "requests": r[1]} for r in self.store.rows(
                f"SELECT path, count(*) c FROM requests WHERE {w} GROUP BY path ORDER BY c DESC LIMIT {n}", p)],
            "status_codes": {str(r[0]): r[1] for r in self.store.rows(
                f"SELECT status, count(*) c FROM requests WHERE {w} GROUP BY status ORDER BY c DESC LIMIT {n}", p)},
            "methods": {str(r[0]): r[1] for r in self.store.rows(
                f"SELECT method, count(*) c FROM requests WHERE {w} GROUP BY method ORDER BY c DESC LIMIT {n}", p)},
            "top_user_agents": [{"user_agent": _t(r[0], 120), "requests": r[1]} for r in self.store.rows(
                f"SELECT user_agent, count(*) c FROM requests WHERE {w} GROUP BY user_agent ORDER BY c DESC LIMIT {n}", p)],
        }

    def _query_logs(self, a: QueryLogsArgs) -> dict:
        if not 1 <= a.limit <= MAX_ROWS:
            return {"error": f"limit must be between 1 and {MAX_ROWS}", "hint": "use log_stats first for aggregates, then page with offset"}
        s, e = self._bounds(a.start, a.end)
        where, p = ["ts >= ?", "ts <= ?"], [s, e]
        if a.ip:
            where.append("src_ip = ?"); p.append(a.ip)
        if a.path_contains:
            where.append("lower(path) LIKE ? ESCAPE '\\'")
            p.append("%" + a.path_contains.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
        if a.status is not None:
            where.append("status = ?"); p.append(a.status)
        if a.method:
            where.append("upper(method) = ?"); p.append(a.method.upper())
        w = " AND ".join(where)
        total = self.store.one(f"SELECT count(*) FROM requests WHERE {w}", p)[0]
        rows = self.store.columns(
            f"""SELECT request_id, ts, src_ip, method, path, status, bytes, user_agent, referer, body
                FROM requests WHERE {w} ORDER BY ts, request_id LIMIT {a.limit} OFFSET {a.offset}""", p)
        for r in rows:
            r["ts"] = r["ts"].isoformat()
            for k in ("path", "referer", "body"):
                r[k] = _t(r[k])
            r["user_agent"] = _t(r["user_agent"], 160)
        return {"total_matches": total, "returned": len(rows), "offset": a.offset, "rows": rows}

    def _decode(self, a: DecodePayloadArgs) -> dict:
        return _decode(a.payload)

    def _match(self, a: MatchSignaturesArgs) -> dict:
        s, e = self._bounds(a.start, a.end)
        where, p = ["ts >= ?", "ts <= ?"], [s, e]
        if a.ip:
            where.append("src_ip = ?"); p.append(a.ip)
        if a.request_ids:
            where.append(f"request_id IN ({','.join('?' * len(a.request_ids))})"); p.extend(a.request_ids)
        rows = self.store.rows(
            f"SELECT request_id, src_ip, path, user_agent, referer, body FROM requests WHERE {' AND '.join(where)}", p)
        by_rule: Counter = Counter()
        rule_ips: dict[str, Counter] = defaultdict(Counter)
        ip_hits: dict[str, Counter] = defaultdict(Counter)
        matched, samples, seen = 0, [], set()
        for rid, ip, path, ua, ref, body in rows:
            hits = match_row(path, ua, ref, body)
            if not hits:
                continue
            matched += 1
            for r in hits:
                by_rule[r.name] += 1
                rule_ips[r.name][ip] += 1
                ip_hits[ip][r.name] += 1
                if (r.name, ip) not in seen and len(samples) < a.max_samples:
                    seen.add((r.name, ip))
                    samples.append({"request_id": rid, "ip": ip, "rule": r.name, "path": _t(path, 200)})
        cls_of = {r.name: r.cls for r in RULES}
        return {
            "scanned": len(rows), "matched_requests": matched,
            "by_rule": {n: {"class": cls_of[n], "count": c, "top_ips": dict(rule_ips[n].most_common(3))}
                        for n, c in by_rule.most_common()},
            "by_ip": [{"ip": ip, "matched": sum(c.values()), "rules": dict(c.most_common(4))}
                      for ip, c in sorted(ip_hits.items(), key=lambda kv: -sum(kv[1].values()))[:10]],
            "samples": samples,
        }


def _clean(schema: dict) -> dict:
    """Drop pydantic noise ('title') so the schema stays small for the model."""
    schema.pop("title", None)
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
    return schema
