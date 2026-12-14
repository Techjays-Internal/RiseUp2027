"""The four Week 1 tools. Framework-agnostic: plain functions plus pydantic argument models.

Every tool is read-only, takes structured filters (never free SQL), caps its output, and returns
`{"error": ..., "hint": ...}` instead of raising, so the model can recover.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Annotated, Any, Callable, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from agent.decoding import decode_payload as _decode
from agent.references import lookup as _lookup
from agent.signatures import RULES, match_row
from agent.store import LogStore, ToolTimeout, parse_time

MAX_ROWS = 50
MAX_FIELD = 512
MAX_RESULT_CHARS = 12_000   # one tool result, as JSON; about 3k tokens


class ToolInputError(ValueError):
    """A bad argument value the model can fix; carries its own hint."""
    def __init__(self, message: str, hint: str):
        super().__init__(message)
        self.hint = hint


def _utc(dt: datetime | None) -> datetime | None:
    """Timestamps without a timezone are read as UTC, the zone the store works in."""
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _safe(e: Exception, n: int = 120) -> str:
    """First line of an exception message with file paths removed: useful to the model, not a leak."""
    first = (str(e).splitlines() or [""])[0]
    return re.sub(r"(?:[A-Za-z]:)?[/\\]\S+", "<path>", first)[:n]


def _t(s: str | None, n: int = MAX_FIELD) -> str | None:
    return None if s is None else (s if len(s) <= n else s[:n] + f"...[+{len(s) - n} chars]")


# ---- argument models (these become the JSON schemas the model sees) -----------------------

def _check_ip(v: str) -> str:
    try:
        ipaddress.ip_address(v.strip())
    except ValueError:
        raise ValueError("not a valid IPv4 or IPv6 address") from None
    return v.strip()


IPAddr = Annotated[str, AfterValidator(_check_ip)]
RequestId = Annotated[str, StringConstraints(min_length=1, max_length=64)]
MAX_OFFSET = 100_000


class Args(BaseModel):
    """Base for every tool: unknown argument names are errors, never silently dropped."""
    model_config = ConfigDict(extra="forbid")


class LogStatsArgs(Args):
    start: str | None = Field(None, description="ISO-8601 start, inside the investigation window. Default: window start.")
    end: str | None = Field(None, description="ISO-8601 end. Default: window end.")
    top_n: int = Field(10, ge=1, le=25, description="How many top entries per list (max 25).")


class QueryLogsArgs(Args):
    ip: IPAddr | None = Field(None, description="Exact source IP (IPv4 or IPv6).")
    path_contains: str | None = Field(None, max_length=200,
                                      description="Case-insensitive substring of the raw request path (max 200 chars).")
    status: int | None = Field(None, ge=100, le=599, description="Exact HTTP status code, 100 to 599.")
    method: str | None = Field(None, pattern=r"^[A-Za-z]{1,10}$", description="HTTP method, e.g. GET.")
    start: str | None = Field(None, description="ISO-8601 start.")
    end: str | None = Field(None, description="ISO-8601 end.")
    limit: int = Field(20, description=f"Rows to return, 1 to {MAX_ROWS}.")
    offset: int = Field(0, ge=0, le=MAX_OFFSET, description=f"Skip this many matching rows (paging, max {MAX_OFFSET}).")


class DecodePayloadArgs(Args):
    payload: str = Field(..., min_length=1, max_length=4000, description="Raw path, parameter or body text to decode.")


class LookupAttackPatternArgs(Args):
    attack_class: Literal["sqli", "xss", "path_traversal", "scanning"] = Field(
        ..., description="Which attack class to read about.")


class MatchSignaturesArgs(Args):
    ip: IPAddr | None = Field(None, description="Only scan requests from this IP.")
    start: str | None = None
    end: str | None = None
    request_ids: list[RequestId] | None = Field(None, max_length=MAX_ROWS, description="Only scan these request IDs.")
    max_samples: int = Field(8, ge=1, le=10, description="Sample hits to return (max 10).")


# ---- the toolbox --------------------------------------------------------------------------

class ToolBox:
    def __init__(self, store: LogStore, period_start: datetime, period_end: datetime):
        self.store, self.p0, self.p1 = store, _utc(period_start), _utc(period_end)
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
            "lookup_attack_pattern": (
                "Short reference for one attack class: what it looks like, benign look-alikes, and what evidence "
                "makes it a campaign. Call it when a signature hit could be benign or the class is unfamiliar.",
                LookupAttackPatternArgs, self._lookup),
            "match_signatures": (
                "Run Sherlog's attack rules (SQLi, XSS, traversal, scanners, shell metacharacters) over the "
                "window or a filtered slice, after decoding. Returns per-rule and per-IP counts and sample "
                "hits. A hit is a lead, not proof: check context (a blog search for 'union select' also matches).",
                MatchSignaturesArgs, self._match),
        }

        # Eval-only switch for the weakened-agent check (EVALS.md): tools named here are removed, so the agent must
        # cope without them. Unset in normal use. It can only take capability away, never add any.
        for name in filter(None, (n.strip() for n in os.environ.get("SHERLOG_DISABLE_TOOLS", "").split(","))):
            if name not in self.registry:   # a typo must not silently give a "weakened" run full capability
                raise ValueError(f"SHERLOG_DISABLE_TOOLS names unknown tool '{name}'; tools are {sorted(self.registry)}")
            del self.registry[name]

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
        fields = sorted(model.model_fields)
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return {"error": f"arguments must be a JSON object, got {type(arguments).__name__}",
                    "hint": f"valid fields for {name}: {fields}"}
        try:
            args = model(**arguments)
        except ValidationError as e:
            first = e.errors()[0]
            where = ".".join(map(str, first["loc"]))
            if first["type"] == "extra_forbidden":
                return {"error": f"unknown argument '{where}'", "hint": f"valid fields for {name}: {fields}"}
            return {"error": f"invalid argument '{where}': {first['msg']}",
                    "hint": "check the tool schema; use log_stats first if unsure what to filter on"}
        try:
            return fn(args)
        except ToolTimeout as e:
            return {"error": str(e), "hint": "narrow the time range, add an ip filter, or lower top_n"}
        except ToolInputError as e:
            return {"error": str(e), "hint": e.hint}
        except ValueError as e:
            return {"error": str(e), "hint": "check argument values"}
        except Exception as e:  # a broken tool must not crash the run
            return {"error": f"tool failed: {type(e).__name__}: {_safe(e)}",
                    "hint": "retry with different arguments or another tool; if it keeps failing, report with what you have"}

    # -- helpers ----------------------------------------------------------------------------
    def _bounds(self, start: str | None, end: str | None) -> tuple[datetime, datetime]:
        try:
            s, e = _utc(parse_time(start)) or self.p0, _utc(parse_time(end)) or self.p1
        except ValueError:
            raise ValueError("start/end must be ISO-8601 timestamps, e.g. 2020-07-18T10:00:00Z") from None
        if s > e:
            raise ValueError("start is after end")
        if s < self.p0 or e > self.p1:
            raise ToolInputError("start/end is outside the investigation window",
                                 f"use times between {self.p0.isoformat()} and {self.p1.isoformat()}, "
                                 "or omit them for the whole window")
        return s, e

    # -- tools ------------------------------------------------------------------------------
    def _log_stats(self, a: LogStatsArgs) -> dict:
        s, e = self._bounds(a.start, a.end)
        w, p = "ts >= ? AND ts <= ?", [s, e]
        total, t0, t1 = self.store.one(f"SELECT count(*), min(ts), max(ts) FROM requests WHERE {w}", p)
        # rows with no readable timestamp can never fall inside a window, so say so once, file-wide
        bad_ts = self.store.one("SELECT count(*) FROM requests WHERE ts IS NULL")[0]
        warn = {"unreadable_timestamps": bad_ts,
                "warning": f"{bad_ts} rows in the file have no readable timestamp and are not counted below"} if bad_ts else {}
        if total == 0:
            return {"total_requests": 0, "note": "no requests in this window", **warn}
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
            **warn, "total_requests": total, "malformed_rows": malformed,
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
        out = {"total_matches": total, "returned": len(rows), "offset": a.offset, "rows": rows}
        while len(rows) > 1 and len(json.dumps(out, default=str)) > MAX_RESULT_CHARS - 300:
            rows.pop()   # per-field caps are not enough: 50 long rows are still 90k+ chars
            out["returned"] = len(rows)
            out["truncated"] = True
            out["hint"] = (f"result size cap reached: only {len(rows)} of the rows fit. Page with "
                           f"offset={a.offset + len(rows)}, or add filters (ip, path_contains, status)")
        if total == 0:
            out["hint"] = "no rows match these filters; loosen them, or use log_stats to see real IPs, paths and statuses"
        elif not rows:
            out["hint"] = f"offset {a.offset} is past the last match; there are {total} matching rows, use a smaller offset"
        return out

    def _lookup(self, a: LookupAttackPatternArgs) -> dict:
        return _lookup(a.attack_class)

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
        return {**({"hint": "no requests matched these filters; loosen them or check log_stats"} if not rows else {}),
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
