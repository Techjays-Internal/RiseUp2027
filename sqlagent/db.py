"""Database tools. Every connection uses the read-only `agent_ro` role from DATABASE_URL;
read-only access and the query timeout are enforced by PostgreSQL, not by this code."""

from __future__ import annotations

import decimal
import datetime as dt
import time
from dataclasses import dataclass, field

import psycopg

from .config import settings


@dataclass
class QueryResult:
    ok: bool
    columns: list[str] = field(default_factory=list)
    rows: list[list] = field(default_factory=list)
    truncated: bool = False
    error: str | None = None
    ms: int = 0


def _jsonable(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.date, dt.datetime, dt.time)):
        return v.isoformat()
    if isinstance(v, (bytes, memoryview)):
        return "<binary>"
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    return v


def _connect() -> psycopg.Connection:
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not set; see .env.example")
    return psycopg.connect(settings.database_url, connect_timeout=5)


def run_sql(sql: str, max_rows: int | None = None) -> QueryResult:
    """Run one query and return at most `max_rows` rows. Errors come back as text the model can act on."""
    max_rows = max_rows or settings.max_result_rows
    t0 = time.perf_counter()
    try:
        with _connect() as conn, conn.cursor() as cur:
            cur.execute(sql)
            if cur.description is None:
                return QueryResult(ok=True, ms=int((time.perf_counter() - t0) * 1000))
            cols = [d.name for d in cur.description]
            rows = cur.fetchmany(max_rows + 1)
            truncated = len(rows) > max_rows
            rows = [[_jsonable(v) for v in r] for r in rows[:max_rows]]
            conn.rollback()  # never commit anything, even though the role can't write
            return QueryResult(True, cols, rows, truncated, None, int((time.perf_counter() - t0) * 1000))
    except psycopg.Error as e:
        msg = (e.diag.message_primary if getattr(e, "diag", None) and e.diag.message_primary else str(e)).strip()
        hint = getattr(e.diag, "message_hint", None) if getattr(e, "diag", None) else None
        return QueryResult(ok=False, error=msg + (f" (hint: {hint})" if hint else ""),
                           ms=int((time.perf_counter() - t0) * 1000))


_SCHEMA_SQL = """
SELECT c.table_name, c.column_name, c.data_type, t.table_type
FROM information_schema.columns c
JOIN information_schema.tables t
  ON t.table_schema = c.table_schema AND t.table_name = c.table_name
WHERE c.table_schema = 'public'
  AND NOT EXISTS (                      -- hide partitions (payment_p2022_01 ...); query the parent
    SELECT 1 FROM pg_inherits i JOIN pg_class ch ON ch.oid = i.inhrelid
    WHERE ch.relname = c.table_name)
ORDER BY t.table_type, c.table_name, c.ordinal_position
"""

# pg_catalog, not information_schema: information_schema.constraint_column_usage only lists
# tables owned by the current role, and agent_ro owns nothing.
_FK_SQL = """
SELECT src.relname, sa.attname, dst.relname, da.attname
FROM pg_constraint con
JOIN pg_class src ON src.oid = con.conrelid
JOIN pg_class dst ON dst.oid = con.confrelid
JOIN pg_namespace n ON n.oid = src.relnamespace AND n.nspname = 'public'
CROSS JOIN LATERAL unnest(con.conkey, con.confkey) AS k(src_att, dst_att)
JOIN pg_attribute sa ON sa.attrelid = src.oid AND sa.attnum = k.src_att
JOIN pg_attribute da ON da.attrelid = dst.oid AND da.attnum = k.dst_att
WHERE con.contype = 'f'
  AND NOT EXISTS (SELECT 1 FROM pg_inherits i WHERE i.inhrelid = src.oid)
ORDER BY 1, 2
"""


def get_schema() -> str:
    """Compact text description of tables, views, columns and foreign keys."""
    cols = run_sql(_SCHEMA_SQL, max_rows=2000)
    fks = run_sql(_FK_SQL, max_rows=500)
    if not cols.ok:
        return f"ERROR reading schema: {cols.error}"
    tables: dict[tuple[str, str], list[str]] = {}
    for table, col, dtype, ttype in cols.rows:
        tables.setdefault((ttype, table), []).append(f"{col} {dtype}")
    lines = []
    for (ttype, table), cs in tables.items():
        kind = "view" if ttype == "VIEW" else "table"
        lines.append(f"{kind} {table}({', '.join(cs)})")
    if fks.ok and fks.rows:
        lines.append("")
        lines.append("foreign keys:")
        seen = set()
        for t, c, rt, rc in fks.rows:
            key = (t, c, rt, rc)
            if key not in seen:
                seen.add(key)
                lines.append(f"  {t}.{c} -> {rt}.{rc}")
    return "\n".join(lines)
