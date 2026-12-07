import re
import time
from typing import Any

import psycopg
from psycopg import errors

from pepsight.harness.retry import call_with_retries
from pepsight.tools.results import ToolResult

MAX_ROWS = 50
MAX_CELL_CHARS = 200
QUERY_ATTEMPTS = 3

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


def describe_db_error(exc: psycopg.Error) -> str:
    message = str(exc).strip() or type(exc).__name__
    if isinstance(exc, errors.QueryCanceled):
        return (
            "The query ran longer than the 15s limit and was cancelled. Make it cheaper: "
            "filter earlier, aggregate in SQL, and avoid row-by-row subqueries."
        )
    if isinstance(exc, errors.UndefinedColumn):
        return (
            f"{message}\nCheck the table's real column names in "
            "information_schema.columns before retrying."
        )
    if isinstance(exc, errors.UndefinedTable):
        return f"{message}\nCall list_tables to see which tables exist."
    if isinstance(exc, errors.SyntaxError):
        return f"SQL syntax error: {message}\nFix the syntax and retry."
    if isinstance(exc, errors.ReadOnlySqlTransaction):
        return "The database refused a write. PepSight is read-only."
    if isinstance(exc, psycopg.OperationalError):
        return (
            f"The database is unavailable after {QUERY_ATTEMPTS} attempts: {message}\n"
            "Do not keep retrying. Tell the user the database could not be reached."
        )
    return f"Database error: {message}"


def _execute(conn: Any, sql: str, capped: bool) -> tuple[list[str], list[tuple]]:
    with conn.cursor() as cur:
        cur.execute(sql)
        columns = [col.name for col in cur.description or []]
        rows = cur.fetchmany(MAX_ROWS + 1) if capped else cur.fetchall()
    return columns, rows


def _fetch(conn: Any, sql: str, capped: bool) -> ToolResult:
    try:
        columns, rows = call_with_retries(
            lambda: _execute(conn, sql, capped),
            retry_on=(psycopg.OperationalError,),
            give_up_on=(errors.QueryCanceled,),
            attempts=QUERY_ATTEMPTS,
            base_delay=0.5,
            sleep=lambda seconds: time.sleep(seconds),
        )
    except psycopg.Error as exc:
        return ToolResult(describe_db_error(exc), is_error=True)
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
