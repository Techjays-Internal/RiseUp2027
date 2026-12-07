"""Read-only log store. The agent's tools only ever see this, never the answer keys."""
from __future__ import annotations

import pathlib
import re
import threading
from datetime import datetime

import duckdb


TOOL_TIMEOUT_S = 10.0
_SELECT_ONLY = re.compile(r"\s*(?:(?:--[^\n]*\n|/\*.*?\*/)\s*)*(select|with)\b", re.I | re.S)


class StoreError(ValueError):
    """The store refused a statement (not a single read-only SELECT/WITH)."""


class ToolTimeout(RuntimeError):
    """A query ran longer than TOOL_TIMEOUT_S and was interrupted."""


def _guard(sql: str) -> None:
    """Guard rail, not a sandbox: only one SELECT/WITH statement ever reaches DuckDB. The real protection
    is that tools take structured filters and never build SQL from model text."""
    body = sql.strip().rstrip(";")
    if not _SELECT_ONLY.match(body) or ";" in body:
        raise StoreError("only a single read-only SELECT is allowed")


class LogStore:
    """A window of requests backed by a parquet file, queried through bound-parameter SQL only."""

    def __init__(self, con: duckdb.DuckDBPyConnection):
        self.con = con
        self.source: dict = {}
        self._lock = threading.RLock()  # frameworks may run a step's tool calls in parallel threads

    @classmethod
    def from_parquet(cls, path: str | pathlib.Path) -> "LogStore":
        con = duckdb.connect()  # in-memory; the parquet file itself is never written
        con.execute("SET TimeZone='UTC'")
        p = str(path).replace("'", "''")
        con.execute(f"CREATE VIEW requests AS SELECT * FROM read_parquet('{p}')")
        return cls(con).lock()

    def lock(self) -> "LogStore":
        """Freeze the connection settings (no switching external access back on, no extensions)."""
        self.con.execute("SET lock_configuration=true")
        return self

    def _run(self, sql: str, params: list | None, fetch):
        _guard(sql)
        with self._lock:
            timer = threading.Timer(TOOL_TIMEOUT_S, self.con.interrupt)
            timer.start()
            try:
                return fetch(self.con.execute(sql, params or []))
            except duckdb.InterruptException:
                raise ToolTimeout(f"query timed out after {TOOL_TIMEOUT_S:g}s") from None
            finally:
                timer.cancel()

    def rows(self, sql: str, params: list | None = None) -> list[tuple]:
        return self._run(sql, params, lambda cur: cur.fetchall())

    def summary(self) -> dict:
        """What the UI shows after connecting: size, time range, requests per hour."""
        n, t0, t1, bad = self.one("SELECT count(*), min(ts), max(ts), count(*) FILTER (WHERE ts IS NULL) FROM requests")
        if not n or t0 is None:
            raise LogFileError("no rows with a readable timestamp in this file")
        hourly = self.rows("SELECT date_trunc('hour', ts) h, count(*) FROM requests WHERE ts IS NOT NULL "
                           "GROUP BY 1 ORDER BY 1")
        return {"rows": n, "start": t0.isoformat(), "end": t1.isoformat(), "unreadable_timestamps": bad,
                "hourly": [[h.isoformat(), c] for h, c in hourly], **self.source}

    def one(self, sql: str, params: list | None = None) -> tuple:
        return self.rows(sql, params)[0]

    def columns(self, sql: str, params: list | None = None) -> list[dict]:
        def fetch(cur):
            names = [d[0] for d in cur.description]
            return [dict(zip(names, r, strict=True)) for r in cur.fetchall()]
        return self._run(sql, params, fetch)


STANDARD = ["request_id", "ts", "src_ip", "method", "path", "protocol", "user_agent", "referer", "host",
            "status", "bytes", "body"]
REQUIRED = ["ts", "src_ip", "method", "path"]
ALIASES = {  # common names in other exports -> ours
    "ts": ["timestamp", "time", "datetime", "@timestamp", "date", "time_local"],
    "src_ip": ["ip", "client_ip", "remote_addr", "clientip", "source_ip", "remote_ip", "c-ip"],
    "method": ["http_method", "verb", "request_method", "cs-method"],
    "path": ["url", "uri", "request_uri", "request_path", "uri_path", "request", "cs-uri-stem"],
    "user_agent": ["ua", "useragent", "http_user_agent", "agent"],
    "status": ["status_code", "http_status", "response_code", "sc-status"],
    "bytes": ["body_bytes_sent", "response_size", "size", "bytes_sent", "sc-bytes"],
    "referer": ["referrer", "http_referer"],
    "request_id": ["id", "req_id"],
}
MAX_FILES = 200
EXTS = {".parquet": "read_parquet", ".csv": "read_csv_auto", ".tsv": "read_csv_auto"}


class LogFileError(ValueError):
    """A problem the user can fix (bad path, wrong format, missing columns). Message is shown in the UI."""


def _sources(path: str | pathlib.Path) -> tuple[list[str], str]:
    p = pathlib.Path(str(path).strip()).expanduser()
    if any(ch in str(p) for ch in "*?["):
        files = sorted(str(f) for f in p.parent.glob(p.name) if f.suffix.lower() in EXTS)
    elif p.is_dir():
        files = sorted(str(f) for f in p.iterdir() if f.is_file() and f.suffix.lower() in EXTS)
    elif p.is_file():
        files = [str(p)] if p.suffix.lower() in EXTS else []
        if not files:
            raise LogFileError(f"unsupported file type '{p.suffix}'. Use .parquet or .csv (or a folder of them).")
    else:
        raise LogFileError(f"path not found: {p}")
    if not files:
        raise LogFileError(f"no .parquet or .csv files found at {p}")
    if len(files) > MAX_FILES:
        raise LogFileError(f"{len(files)} files found; point at one log file or a folder with at most {MAX_FILES}")
    kinds = {EXTS[pathlib.Path(f).suffix.lower()] for f in files}
    if len(kinds) > 1:
        raise LogFileError("mixed parquet and csv files; point at one type")
    return files, kinds.pop()


def open_logs(path: str | pathlib.Path) -> "LogStore":
    """Open a file, folder or glob of parquet/csv logs as a LogStore with the standard `requests` view.
    Columns are matched by name (with a few common aliases); missing optional columns become NULL."""
    files, reader = _sources(path)
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    arr = "[" + ",".join("'" + f.replace("'", "''") + "'" for f in files) + "]"
    opts = ", union_by_name=true" if reader == "read_parquet" else ", union_by_name=true, all_varchar=true"  # we cast ourselves
    try:
        cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM {reader}({arr}{opts})").fetchall()]
    except duckdb.Error as e:
        raise LogFileError(f"could not read the file: {str(e).splitlines()[0][:200]}") from e
    low = {c.lower(): c for c in cols}

    def find(std: str) -> str | None:
        for name in [std, *ALIASES.get(std, [])]:
            if name in low:
                return low[name]
        return None

    pick = {s: find(s) for s in STANDARD}
    missing = [r for r in REQUIRED if pick[r] is None]
    if missing:
        raise LogFileError(f"missing required column(s): {', '.join(missing)}. Found {len(cols)} columns, starting with: {', '.join(cols[:5])}")
    q = lambda c: '"' + c.replace('"', '""') + '"'  # noqa: E731
    sel = []
    for s in STANDARD:
        src = pick[s]
        if s == "ts":
            sel.append(f"TRY_CAST({q(src)} AS TIMESTAMPTZ) AS ts")
        elif s == "status" or s == "bytes":
            sel.append(f"TRY_CAST({q(src)} AS BIGINT) AS {s}" if src else f"CAST(NULL AS BIGINT) AS {s}")
        elif s == "request_id":
            sel.append(f"CAST({q(src)} AS VARCHAR) AS request_id" if src else
                       "'r' || lpad(CAST(row_number() OVER () AS VARCHAR), 8, '0') AS request_id")
        else:
            sel.append(f"CAST({q(src)} AS VARCHAR) AS {s}" if src else f"CAST(NULL AS VARCHAR) AS {s}")
    con.execute(f"CREATE VIEW requests AS SELECT {', '.join(sel)} FROM {reader}({arr}{opts})")
    store = LogStore(con).lock()
    store.source = {"files": len(files), "mapped": {k: v for k, v in pick.items() if v and v != k},
                    "missing_optional": [k for k, v in pick.items() if v is None]}
    return store


def parse_time(s: str | datetime | None) -> datetime | None:
    if s is None or isinstance(s, datetime):
        return s
    return datetime.fromisoformat(s.replace("Z", "+00:00"))
