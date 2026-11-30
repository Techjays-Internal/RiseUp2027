"""Run history in one SQLite file (stdlib, no server). Holds owner documents' findings: keep data/ private."""
import json
import os
import sqlite3
from dataclasses import asdict
from pathlib import Path

from verity.reports.master import risk_rating

DB = Path(os.getenv("VERITY_DB", "data/verity.db"))


def _conn(db: Path = DB) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(db, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)  # never follow a planted symlink
    try:
        if os.fstat(fd).st_uid != os.getuid():
            raise PermissionError(f"refusing to use {db}: owned by another user")
        os.fchmod(fd, 0o600)  # owner-only, even if the file already existed
    finally:
        os.close(fd)
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS runs (
        run_id TEXT PRIMARY KEY, company TEXT, domain TEXT, rating TEXT, findings TEXT, unknowns TEXT,
        stop_reason TEXT, tokens INTEGER, latency_ms INTEGER, report TEXT, trace_path TEXT,
        created TEXT DEFAULT CURRENT_TIMESTAMP)""")
    return c


def save(company: dict, result, report: str, db: Path = DB) -> None:
    with _conn(db) as c:
        c.execute("INSERT INTO runs (run_id, company, domain, rating, findings, unknowns, stop_reason, tokens, "
                  "latency_ms, report, trace_path) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (result.run_id, company.get("name", company["domain"]), company["domain"],
                   risk_rating(result.findings, result.unknowns, result.not_assessed, result.stop_reason == "finished"), json.dumps([asdict(f) for f in result.findings], default=lambda o: o.model_dump()),
                   json.dumps(result.unknowns), result.stop_reason, result.prompt_tokens + result.completion_tokens,
                   result.latency_ms, report, str(result.trace_path)))


def history(db: Path = DB) -> list[dict]:
    with _conn(db) as c:
        return [dict(r) for r in c.execute(
            "SELECT run_id, company, domain, rating, findings, unknowns, stop_reason, tokens, latency_ms, created "
            "FROM runs ORDER BY created DESC, run_id DESC")]
