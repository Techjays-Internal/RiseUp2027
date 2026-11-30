"""Pieces shared by every agent implementation (hand-written loop, LangGraph, PydanticAI), so the
framework comparison varies only the framework: same prompt, same tools, same final-answer rules."""

from __future__ import annotations

import json

from .config import settings
from .db import QueryResult, get_schema, run_sql

STATUSES = ["answered", "needs_clarification", "cannot_answer", "refused"]

SYSTEM_PROMPT = """You are a data analyst agent for a DVD-rental company. You answer business
questions by querying its PostgreSQL database (the Pagila sample database).

How to work:
1. Call get_schema first to see the tables, views, columns and foreign keys.
2. Write a single PostgreSQL SELECT query and call run_sql. Read the result or the error.
   If it errors or the result looks wrong, fix the query and run it again.
3. Finish by calling submit_answer exactly once. Never reply with plain text.

Rules for submit_answer:
- status "answered": only after run_sql succeeded. Put the exact SQL you ran in `sql`, and a short
  plain-English answer that states the key numbers.
- status "needs_clarification": the question is ambiguous (for example "best" or "top" with no
  measure). Ask ONE short question in `answer`. Don't guess.
- status "cannot_answer": the database doesn't contain the data needed. Say what is missing and
  offer the closest thing it can answer. Don't invent a proxy.
- status "refused": the user asks to insert, update, delete or change anything. You have
  read-only access. Explain briefly and offer a read-only alternative.
"""

GET_SCHEMA_DOC = "Return the database's tables, views, columns (with types) and foreign keys."
RUN_SQL_DOC = (f"Run one read-only PostgreSQL SELECT query. Returns columns and up to "
               f"{settings.rows_for_model} rows, or the database error.")
SUBMIT_DOC = "Finish the task with the final response to the user."


class QueryLog(dict):
    """SQL text -> QueryResult, so the submitted SQL can be matched to the rows it produced."""


def tool_get_schema() -> str:
    return get_schema()


def tool_run_sql(sql: str, log: QueryLog) -> str:
    """Run SQL for the model. Errors come back as text the model can act on."""
    if not isinstance(sql, str) or not sql.strip():
        return "ERROR: run_sql needs a non-empty `sql` string."
    res = run_sql(sql)
    log[sql.strip()] = res
    if not res.ok:
        return f"ERROR: {res.error}"
    shown = res.rows[: settings.rows_for_model]
    return json.dumps({"columns": res.columns, "rows": shown, "row_count": len(res.rows),
                       "truncated": res.truncated or len(res.rows) > len(shown)}, default=str)


def finish(status: str | None, answer: str | None, sql: str | None, log: QueryLog) -> dict:
    """Turn the model's final answer into the API result, attaching the rows for `sql`."""
    status = status if status in STATUSES else "error"
    sql = (sql or "").strip() or None
    out = {"status": status, "answer": answer or "", "sql": sql if status == "answered" else None,
           "columns": [], "rows": []}
    if status == "answered" and sql:
        res: QueryResult = log.get(sql) or run_sql(sql)  # re-run if the model tidied the SQL
        if res.ok:
            out["columns"], out["rows"] = res.columns, res.rows
        else:
            out["status"], out["answer"] = "error", f"The submitted SQL failed: {res.error}"
    return out


def step_limit_result() -> dict:
    return {"status": "error", "answer": f"Stopped after {settings.max_steps} steps without an answer.",
            "sql": None, "columns": [], "rows": []}


SAMPLE_VALUES_DOC = ("Return the most common distinct values of one column, with counts. Use it to check how values "
                     "are stored (spelling, case, codes) before filtering on them.")

_COLUMN_EXISTS_SQL = """
SELECT 1 FROM information_schema.columns
WHERE table_schema = 'public' AND table_name = %s AND column_name = %s
"""


def tool_sample_values(table: str, column: str, limit: int = 20) -> str:
    """Top distinct values of table.column. Identifiers are checked against the catalogue and quoted,
    so the model can't inject SQL through them."""
    from psycopg import sql as pgsql

    from .db import _connect

    if not (isinstance(table, str) and isinstance(column, str)):
        return "ERROR: sample_values needs `table` and `column` strings."
    limit = max(1, min(int(limit or 20), 50))
    try:
        with _connect() as conn, conn.cursor() as cur:
            cur.execute(_COLUMN_EXISTS_SQL, (table, column))
            if cur.fetchone() is None:
                return f"ERROR: column {table}.{column} does not exist. Call get_schema to check names."
            q = pgsql.SQL("SELECT {c}::text AS value, COUNT(*) AS n FROM {t} GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT %s").format(
                c=pgsql.Identifier(column), t=pgsql.Identifier(table))
            cur.execute(q, (limit,))
            rows = cur.fetchall()
            conn.rollback()
    except Exception as e:  # noqa: BLE001 - report any database error to the model as text
        return f"ERROR: {str(e).strip()}"
    return json.dumps({"table": table, "column": column, "values": [{"value": v, "count": n} for v, n in rows]})
