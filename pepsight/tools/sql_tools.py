import re
from typing import Any

import psycopg

from pepsight.tools.results import ToolResult

MAX_ROWS = 50
MAX_CELL_CHARS = 200

SQL_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_tables",
            "description": (
                "List every table in the Pepcare database's public schema with its "
                "approximate row count. Call this first to find which tables might hold "
                "the data a question is about."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_query",
            "description": (
                "Run one read-only PostgreSQL SELECT (or WITH ... SELECT) statement and "
                f"return up to {MAX_ROWS} rows. Use it both to inspect structure, e.g. "
                "SELECT column_name, data_type FROM information_schema.columns WHERE "
                "table_name = 'practice_master', and to compute answers. Aggregate in "
                "SQL (COUNT, SUM, GROUP BY) instead of fetching raw rows."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "A single SELECT or WITH statement.",
                    }
                },
                "required": ["sql"],
                "additionalProperties": False,
            },
        },
    },
]

LIST_TABLES_SQL = """
SELECT c.relname AS table_name, c.reltuples::bigint AS approx_rows
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r'
ORDER BY c.relname
"""

_READ_ONLY_START = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)


class QueryRejected(ValueError):
    pass


def validate_sql(sql: str) -> str:
    statement = sql.strip().rstrip(";").strip()
    if not statement:
        raise QueryRejected("The query is empty.")
    if ";" in statement:
        raise QueryRejected("Only one statement is allowed per call. Remove the ';'.")
    if not _READ_ONLY_START.match(statement):
        raise QueryRejected(
            "Only SELECT or WITH queries are allowed. PepSight is read-only and cannot "
            "modify data."
        )
    return statement


def format_rows(columns: list[str], rows: list[tuple], truncated: bool) -> str:
    if not rows:
        return f"0 rows. Columns: {', '.join(columns)}"
    lines = [" | ".join(columns)]
    for row in rows:
        cells = [_format_cell(value) for value in row]
        lines.append(" | ".join(cells))
    footer = f"{len(rows)} rows"
    if truncated:
        footer += f" (truncated to the first {MAX_ROWS}; aggregate in SQL for totals)"
    return "\n".join(lines + [footer])


def _format_cell(value: Any) -> str:
    text = "NULL" if value is None else str(value)
    if len(text) > MAX_CELL_CHARS:
        return text[:MAX_CELL_CHARS] + "..."
    return text


def _fetch(conn: psycopg.Connection, sql: str, capped: bool) -> ToolResult:
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
            columns = [col.name for col in cur.description or []]
            rows = cur.fetchmany(MAX_ROWS + 1) if capped else cur.fetchall()
    except psycopg.Error as exc:
        message = str(exc).strip() or type(exc).__name__
        return ToolResult(f"Database error: {message}", is_error=True)
    truncated = capped and len(rows) > MAX_ROWS
    return ToolResult(format_rows(columns, rows[:MAX_ROWS] if truncated else rows, truncated))


def list_tables(conn: psycopg.Connection) -> ToolResult:
    return _fetch(conn, LIST_TABLES_SQL, capped=False)


def run_query(conn: psycopg.Connection, sql: str) -> ToolResult:
    try:
        statement = validate_sql(sql)
    except QueryRejected as exc:
        return ToolResult(f"Query rejected: {exc}", is_error=True)
    return _fetch(conn, statement, capped=True)
