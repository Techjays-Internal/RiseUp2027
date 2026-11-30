"""
tools.py: the 4 tools InsightPilot's agent is allowed to use.

WHAT IS A "TOOL"?
    The AI model (Claude) can't touch our database by itself. It can only *ask*
    us to run a function, e.g. "please call run_sql with this query". Our code
    runs the function and sends the result back. These functions are the tools.

    The agent works the way you would on a new dataset:
        1. list_tables            -> "what tables exist?"
        2. describe_table         -> "what columns does this table have? show me a few rows"
        3. get_metric_definitions -> "how does the business define Net Revenue?" (the glossary)
        4. run_sql                -> "run this query and show me the result"

SAFETY (basic for Week 1, hardened in Week 2)
    - The database is opened READ-ONLY, so even a bad query can't change data.
    - run_sql only accepts a single SELECT / WITH statement.
    - Results are capped at MAX_ROWS so a huge result can't flood the model.

TOOL_SCHEMAS at the bottom describes each tool to the model (name, purpose, inputs).
The model reads those descriptions to decide which tool to call, so they matter.

SELF-TEST
    python agent/tools.py
"""

from __future__ import annotations

import datetime as dt
import decimal
import json
import re
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent.parent      # .../insightpilot
DB_PATH = ROOT / "data" / "sales.duckdb"
GLOSSARY_PATH = ROOT / "model" / "metrics.yaml"
MAX_ROWS = 200


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _connect() -> duckdb.DuckDBPyConnection:
    """Open the database read-only (no INSERT/UPDATE/DELETE possible)."""
    if not DB_PATH.exists():
        raise FileNotFoundError(f"{DB_PATH} not found. Run: python data/generate.py")
    return duckdb.connect(str(DB_PATH), read_only=True)


def _glossary() -> dict:
    with open(GLOSSARY_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _jsonable(value):
    """DuckDB returns Decimal and date objects; turn them into plain JSON types."""
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return value


# ---------------------------------------------------------------------------
# Tool 1: list_tables
# ---------------------------------------------------------------------------
def list_tables() -> dict:
    """All tables with their description, grain and row count."""
    g = _glossary()
    con = _connect()
    try:
        out = []
        for (name,) in con.execute("SELECT table_name FROM information_schema.tables "
                                   "ORDER BY table_name").fetchall():
            meta = g["tables"].get(name, {})
            out.append({
                "table": name,
                "description": meta.get("description", ""),
                "grain": meta.get("grain", ""),
                "row_count": con.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0],
            })
        return {"tables": out, "relationships": g["relationships"]}
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Tool 2: describe_table
# ---------------------------------------------------------------------------
def describe_table(table: str) -> dict:
    """Columns (type + business description) and 3 sample rows for one table."""
    g = _glossary()
    con = _connect()
    try:
        known = [r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables").fetchall()]
        if table not in known:
            # Error written so the model can fix its next call, not a stack trace.
            return {"error": f"Unknown table '{table}'.", "available_tables": known}
        col_desc = g["tables"].get(table, {}).get("columns", {})
        cols = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = ? ORDER BY ordinal_position", [table]).fetchall()
        sample = con.execute(f'SELECT * FROM "{table}" LIMIT 3')
        names = [d[0] for d in sample.description]
        rows = [{n: _jsonable(v) for n, v in zip(names, r)} for r in sample.fetchall()]
        return {
            "table": table,
            "columns": [{"name": c, "type": t, "description": col_desc.get(c, "")} for c, t in cols],
            "sample_rows": rows,
        }
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Tool 3: get_metric_definitions
# ---------------------------------------------------------------------------
def get_metric_definitions(metric: str | None = None) -> dict:
    """
    Business definitions from the glossary.
    metric=None -> everything (metrics, rules, synonyms, dataset notes).
    metric="sales" -> resolves the synonym and returns just that metric + rules.
    """
    g = _glossary()
    base = {"dataset": g["dataset"], "rules": g["rules"]}
    if not metric:
        return {**base, "metrics": g["metrics"], "synonyms": g["synonyms"]}
    key = metric.strip().lower()
    key = g["synonyms"].get(key, key).replace(" ", "_")
    if key not in g["metrics"]:
        return {"error": f"No metric called '{metric}'.",
                "available_metrics": list(g["metrics"]),
                "synonyms": g["synonyms"]}
    return {**base, "metric": key, **g["metrics"][key]}


# ---------------------------------------------------------------------------
# Tool 4: run_sql
# ---------------------------------------------------------------------------
_READ_ONLY = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)


def run_sql(sql: str) -> dict:
    """Run ONE read-only SELECT/WITH query. Returns columns + up to MAX_ROWS rows."""
    stripped = sql.strip().rstrip(";").strip()
    if not _READ_ONLY.match(stripped):
        return {"error": "Only read-only queries are allowed: start with SELECT or WITH."}
    if ";" in stripped:
        return {"error": "Send exactly one SQL statement (no ';' in the middle)."}
    con = _connect()
    try:
        cur = con.execute(stripped)
        names = [d[0] for d in cur.description]
        rows = cur.fetchmany(MAX_ROWS + 1)
        truncated = len(rows) > MAX_ROWS
        rows = rows[:MAX_ROWS]
        return {
            "columns": names,
            "rows": [[_jsonable(v) for v in r] for r in rows],
            "row_count": len(rows),
            "truncated": truncated,
        }
    except duckdb.Error as e:
        # Give the model the database's own message so it can correct the SQL.
        return {"error": f"SQL error: {e}",
                "hint": "Check table/column names with describe_table and try again."}
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Tool registry + schemas (what the model sees). Used from Wednesday on.
# ---------------------------------------------------------------------------
TOOLS = {
    "list_tables": list_tables,
    "describe_table": describe_table,
    "get_metric_definitions": get_metric_definitions,
    "run_sql": run_sql,
}

TOOL_SCHEMAS = [
    {
        "name": "list_tables",
        "description": "List every source table with its description, grain, row count, "
                       "and how the tables join. Call this first on a new question.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "describe_table",
        "description": "Show one table's columns (type + business meaning) and 3 sample rows.",
        "input_schema": {
            "type": "object",
            "properties": {"table": {"type": "string", "description": "Table name, e.g. 'orders'."}},
            "required": ["table"],
        },
    },
    {
        "name": "get_metric_definitions",
        "description": "Get the official business definition (and SQL expression) of a metric "
                       "such as net revenue, AOV, margin, plus the business rules every answer "
                       "must follow. Always check this before calculating a business metric.",
        "input_schema": {
            "type": "object",
            "properties": {"metric": {"type": "string",
                                      "description": "Metric name or synonym, e.g. 'sales'. "
                                                     "Omit to get all metrics."}},
        },
    },
    {
        "name": "run_sql",
        "description": f"Run ONE read-only DuckDB SQL query (SELECT or WITH). "
                       f"Returns at most {MAX_ROWS} rows. Aggregate in SQL rather than "
                       f"fetching raw rows.",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string", "description": "The SQL query."}},
            "required": ["sql"],
        },
    },
]


def call_tool(name: str, args: dict) -> dict:
    """Run a tool by name. Unknown tools and bad arguments come back as errors, not crashes."""
    fn = TOOLS.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'.", "available_tools": list(TOOLS)}
    try:
        return fn(**(args or {}))
    except TypeError as e:
        return {"error": f"Bad arguments for {name}: {e}"}


# ---------------------------------------------------------------------------
# Self-test: run each tool by hand. No AI involved.
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    def show(title, result):
        print(f"\n=== {title}")
        print(json.dumps(result, indent=2)[:1200])

    show("list_tables()", list_tables())
    show("describe_table('orders')", describe_table("orders"))
    show("describe_table('sales')  <- wrong name, should return a helpful error",
         describe_table("sales"))
    show("get_metric_definitions('revenue')  <- synonym for net_revenue",
         get_metric_definitions("revenue"))
    show("run_sql(net revenue by region, Q3 2026)", run_sql("""
        SELECT c.region,
               ROUND(SUM(oi.quantity * oi.unit_price - oi.discount_amount
                         - COALESCE(r.refund_amount, 0)), 2) AS net_revenue
        FROM order_items oi
        JOIN orders o     ON o.order_id = oi.order_id
        JOIN customers c  ON c.customer_id = o.customer_id
        LEFT JOIN returns r ON r.order_item_id = oi.order_item_id
        WHERE o.status = 'Completed'
          AND o.order_date BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
        GROUP BY c.region ORDER BY net_revenue DESC"""))
    show("run_sql('DELETE FROM orders')  <- must be BLOCKED", run_sql("DELETE FROM orders"))
    show("run_sql('SELECT 1; DROP TABLE orders')  <- must be BLOCKED",
         run_sql("SELECT 1; DROP TABLE orders"))
    show("run_sql(typo in column)  <- SQL error the model can learn from",
         run_sql("SELECT regoin FROM customers"))
