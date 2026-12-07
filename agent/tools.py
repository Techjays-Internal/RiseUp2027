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

SAFETY (basic for Week 1, hardened in Week 2: see DECISIONS #13)
    - The database is opened READ-ONLY, so even a bad query can't change data.
    - File access is switched OFF in DuckDB, so a SELECT can't read files on this laptop
      (e.g. read_csv('.env') would otherwise leak secrets).
    - run_sql only accepts a single SELECT / WITH statement, and rejects write/admin keywords
      (DELETE, DROP, COPY, ATTACH, ...) anywhere in the query.
    - Every input is checked before the tool runs (type, length, known argument names).
    - Slow queries are stopped after SQL_TIMEOUT_S seconds.
    - Results are capped at MAX_ROWS so a huge result can't flood the model.
    - A tool that crashes returns {"error": ...} instead of crashing the agent.

ERRORS ARE WRITTEN FOR THE MODEL
    Every error says what went wrong AND what to do next (a hint, the valid names, the closest
    match), so Claude can fix its next call instead of giving up.

FAULT INJECTION (for testing the harness by hand)
    INSIGHTPILOT_FAULT=run_sql:down      -> that tool fails as if the database were offline
    INSIGHTPILOT_FAULT=run_sql:garbage   -> it returns malformed data
    INSIGHTPILOT_FAULT=run_sql:empty     -> it returns no rows
    INSIGHTPILOT_FAULT=run_sql:slow      -> it takes longer than the timeout

TOOL_SCHEMAS at the bottom describes each tool to the model (name, purpose, inputs).
The model reads those descriptions to decide which tool to call, so they matter.

SELF-TEST
    python agent/tools.py
"""

from __future__ import annotations

import datetime as dt
import decimal
import difflib
import json
import os
import re
import threading
import time
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent.parent      # .../insightpilot
# INSIGHTPILOT_DB lets a test point the tools at another copy (evals/injection_test.py uses a poisoned one)
DB_PATH = Path(os.getenv("INSIGHTPILOT_DB") or ROOT / "data" / "sales.duckdb")
GLOSSARY_PATH = ROOT / "model" / "metrics.yaml"
MAX_ROWS = 200
SQL_TIMEOUT_S = 15          # a query on this data takes well under 1 s; 15 s means something is wrong
MAX_SQL_CHARS = 8000        # longer than any sensible query; stops runaway inputs
MAX_NAME_CHARS = 100        # table / metric names


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _connect() -> duckdb.DuckDBPyConnection:
    """Open the database read-only (no INSERT/UPDATE/DELETE possible) with file access off
    (no read_csv / read_parquet / COPY on files of this laptop)."""
    if not DB_PATH.exists():
        raise FileNotFoundError(f"{DB_PATH} not found. Run: python data/generate.py")
    return duckdb.connect(str(DB_PATH), read_only=True, config={"enable_external_access": False})


def _check_text(value, field: str, max_len: int) -> dict | None:
    """Input validation: return an error dict the model can act on, or None if the input is fine."""
    if not isinstance(value, str):
        return {"error": f"'{field}' must be text, got {type(value).__name__}."}
    if not value.strip():
        return {"error": f"'{field}' is empty."}
    if len(value) > max_len:
        return {"error": f"'{field}' is too long ({len(value)} characters, max {max_len})."}
    return None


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
    if bad := _check_text(table, "table", MAX_NAME_CHARS):
        return bad
    table = table.strip().strip('"').lower()
    g = _glossary()
    con = _connect()
    try:
        known = [r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables").fetchall()]
        if table not in known:
            # Error written so the model can fix its next call, not a stack trace.
            return {"error": f"Unknown table '{table}'.", "available_tables": known,
                    "did_you_mean": difflib.get_close_matches(table, known, n=2)}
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

    NAME MATCHING (Week 2 fix for DECISIONS #12, issue 1: 4/14 questions guessed a wrong name)
        "Gross Margin", "gross-margin", "gross margin %"  -> gross_margin_pct
        exact name -> synonym -> a metric whose name starts with it -> otherwise an error that
        lists the closest names, so the next call can't miss.
    """
    g = _glossary()
    base = {"dataset": g["dataset"], "rules": g["rules"]}
    if metric is None or (isinstance(metric, str) and not metric.strip()):
        return {**base, "metrics": g["metrics"], "synonyms": g["synonyms"]}
    if bad := _check_text(metric, "metric", MAX_NAME_CHARS):
        return bad
    key = _resolve_metric(metric, g)
    if key is None:
        names = list(g["metrics"]) + list(g["synonyms"])
        close = difflib.get_close_matches(_norm(metric), [_norm(n) for n in names], n=3, cutoff=0.5)
        return {"error": f"No metric called '{metric}'.",
                "did_you_mean": close,
                "available_metrics": list(g["metrics"]),
                "hint": "Call again with one of these names, or omit 'metric' to get all definitions. "
                        "If none fits, the data may not cover this question."}
    return {**base, "metric": key, **g["metrics"][key]}


def _norm(name: str) -> str:
    """'Gross Margin %' -> 'gross_margin_pct';  'basket-size' -> 'basket_size'."""
    n = name.strip().lower().replace("%", " pct").replace("-", " ")
    return re.sub(r"[^a-z0-9]+", "_", n).strip("_")


def _resolve_metric(metric: str, g: dict) -> str | None:
    """Find the glossary metric a name refers to, or None."""
    key = _norm(metric)
    if key in g["metrics"]:
        return key
    synonyms = {_norm(k): v for k, v in g["synonyms"].items()}
    if key in synonyms:
        return synonyms[key]
    starts = [m for m in g["metrics"] if m.startswith(key)]           # "gross_margin" -> gross_margin_pct
    if len(starts) == 1:
        return starts[0]
    return None


# ---------------------------------------------------------------------------
# Tool 4: run_sql
# ---------------------------------------------------------------------------
_READ_ONLY = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
# Words that write or administer, rejected anywhere in the query (outside quotes/comments).
# Week 2 found "WITH x AS (SELECT 1) DELETE FROM orders" passed the start-of-query check;
# the read-only database still blocked it, but each layer should hold on its own.
_FORBIDDEN = re.compile(r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|CREATE|ALTER|TRUNCATE|REPLACE\s+INTO|"
                        r"COPY|ATTACH|DETACH|EXPORT|IMPORT|INSTALL|LOAD|PRAGMA|SET|RESET|CALL|"
                        r"CHECKPOINT|VACUUM|GRANT|REVOKE)\b", re.IGNORECASE)


def _code_only(sql: str) -> str:
    """The query without comments and quoted text, so 'DELETE' inside a string value is allowed."""
    sql = re.sub(r"--[^\n]*", " ", sql)                       # -- line comments
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)          # /* block comments */
    sql = re.sub(r"'(?:[^']|'')*'", "''", sql)                # 'text values'
    return re.sub(r'"(?:[^"]|"")*"', '""', sql)               # "quoted names"


def check_sql(sql: str) -> dict | None:
    """The SELECT-only guard on its own (unit-tested in tests/test_tools.py). None = allowed."""
    if bad := _check_text(sql, "sql", MAX_SQL_CHARS):
        return bad
    code = _code_only(sql).strip().rstrip(";").strip()
    if not _READ_ONLY.match(code):
        return {"error": "Only read-only queries are allowed: start with SELECT or WITH.",
                "hint": "This agent cannot change data. Answer the user with what you can read."}
    if ";" in code:
        return {"error": "Send exactly one SQL statement (no ';' in the middle)."}
    if m := _FORBIDDEN.search(code):
        return {"error": f"'{m.group(1).upper()}' is not allowed: queries must only read data.",
                "hint": "This agent cannot change data or the database. Use a plain SELECT."}
    return None


def run_sql(sql: str) -> dict:
    """Run ONE read-only SELECT/WITH query. Returns columns + up to MAX_ROWS rows."""
    if bad := check_sql(sql):
        return bad
    stripped = sql.strip().rstrip(";").strip()
    con = _connect()
    # Timeout: DuckDB has no per-query timeout, so a timer interrupts the query from outside.
    timer = threading.Timer(SQL_TIMEOUT_S, con.interrupt)
    timer.start()
    t0 = time.perf_counter()
    try:
        cur = con.execute(stripped)
        names = [d[0] for d in cur.description]
        rows = cur.fetchmany(MAX_ROWS + 1)
        truncated = len(rows) > MAX_ROWS
        rows = rows[:MAX_ROWS]
        out = {
            "columns": names,
            "rows": [[_jsonable(v) for v in r] for r in rows],
            "row_count": len(rows),
            "truncated": truncated,
        }
        if not rows:   # an empty result is easy to misread as "the answer is zero"
            out["note"] = ("No rows matched. Before answering, check the filters: date range, "
                           "status values, spelling of names (see sample rows in describe_table).")
        if truncated:
            out["note"] = f"Only the first {MAX_ROWS} rows are shown. Aggregate in SQL instead."
        return out
    except duckdb.InterruptException:
        return {"error": f"Query stopped after {SQL_TIMEOUT_S} s (too slow).",
                "hint": "Add filters, aggregate earlier, and check joins aren't multiplying rows."}
    except duckdb.Error as e:
        # Give the model the database's own message so it can correct the SQL.
        if time.perf_counter() - t0 >= SQL_TIMEOUT_S:
            return {"error": f"Query stopped after {SQL_TIMEOUT_S} s (too slow).",
                    "hint": "Add filters, aggregate earlier, and check joins aren't multiplying rows."}
        return {"error": f"SQL error: {e}",
                "hint": "Check table/column names with describe_table and try again."}
    finally:
        timer.cancel()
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
            "properties": {"table": {"type": "string",
                                     "description": "Exact table name from list_tables, "
                                                    "e.g. 'orders' or 'order_items'."}},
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
                                      "description": "Metric name or business synonym, e.g. "
                                                     "'net_revenue', 'sales', 'aov', 'gross_margin_pct'. "
                                                     "Omit to get every metric, synonym and rule."}},
        },
    },
    {
        "name": "run_sql",
        "description": f"Run ONE read-only DuckDB SQL query (SELECT or WITH). "
                       f"Returns at most {MAX_ROWS} rows. Aggregate in SQL rather than "
                       f"fetching raw rows.",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string",
                                   "description": "One DuckDB SELECT or WITH query, no semicolons "
                                                  f"in the middle. At most {MAX_ROWS} rows come back."}},
            "required": ["sql"],
        },
    },
]


def validate_args(name: str, args) -> dict | None:
    """Check arguments against the tool's schema BEFORE running it. None = valid."""
    schema = next(s["input_schema"] for s in TOOL_SCHEMAS if s["name"] == name)
    props, required = schema.get("properties", {}), schema.get("required", [])
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return {"error": f"Arguments for {name} must be an object, got {type(args).__name__}."}
    unknown = [k for k in args if k not in props]
    missing = [k for k in required if k not in args]
    if unknown or missing:
        return {"error": f"Bad arguments for {name}.",
                "unknown": unknown, "missing": missing, "expected": list(props)}
    for k, v in args.items():
        if props[k].get("type") == "string" and v is not None and not isinstance(v, str):
            return {"error": f"'{k}' for {name} must be text, got {type(v).__name__}."}
    return None


def _fault(name: str):
    """Fault injection for hand tests (see the module docstring). Returns a fake result or None."""
    spec = os.getenv("INSIGHTPILOT_FAULT", "")
    tool, _, mode = spec.partition(":")
    if tool != name:
        return None
    if mode == "down":
        raise ConnectionError("database unavailable (injected fault)")
    if mode == "garbage":
        return "\x00<<corrupted>>"            # not the dict a tool should return
    if mode == "empty":
        return {"columns": [], "rows": [], "row_count": 0, "truncated": False}
    if mode == "slow":
        time.sleep(SQL_TIMEOUT_S + 1)
        raise TimeoutError(f"tool took longer than {SQL_TIMEOUT_S} s (injected fault)")
    return None


def call_tool(name: str, args: dict) -> dict:
    """Run a tool by name. EVERY problem comes back as an error dict the model can act on:
    unknown tool, invalid arguments, the tool crashing, or the tool returning malformed data."""
    fn = TOOLS.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'.", "available_tools": list(TOOLS)}
    if bad := validate_args(name, args):
        return bad
    try:
        result = _fault(name)
        if result is None:
            result = fn(**(args or {}))
    except Exception as e:                                    # crash, outage, timeout...
        return {"error": f"Tool {name} failed: {type(e).__name__}: {e}",
                "hint": "This is a system problem, not your query. Retry once; if it fails again, "
                        "tell the user the data is temporarily unavailable. Never guess numbers."}
    if not isinstance(result, dict):
        return {"error": f"Tool {name} returned malformed data.",
                "hint": "Retry once; if it happens again, tell the user. Never guess numbers."}
    return result


# ---------------------------------------------------------------------------
# Loop detection (Week 2, Wednesday). One LoopGuard per question.
#   An agent that sends the SAME tool call with the SAME arguments again is stuck: the data is
#   read-only, so the answer can't have changed. Instead of running it again we tell Claude so.
#   Exception: if the earlier call FAILED (e.g. database briefly down), one identical retry is
#   allowed, because that is exactly what the error hint asks for.
# ---------------------------------------------------------------------------
class LoopGuard:
    def __init__(self):
        self.calls: dict[str, list[bool]] = {}      # call key -> [succeeded?] for each earlier run

    @staticmethod
    def key(name: str, args) -> str:
        if isinstance(args, dict):
            args = {k: (" ".join(v.split()) if isinstance(v, str) else v)   # ignore extra spaces/newlines
                    for k, v in args.items() if v is not None}
        return f"{name}:{json.dumps(args, sort_keys=True, default=str)}"

    def check(self, name: str, args) -> dict | None:
        """None = go ahead. Otherwise an error dict to return instead of running the tool."""
        earlier = self.calls.get(self.key(name, args), [])
        if not earlier or (len(earlier) == 1 and not earlier[0]):
            return None
        return {"error": f"Repeated call: {name} was already called with exactly these arguments "
                         f"({len(earlier)}x). The data is read-only, so the result would be the same.",
                "hint": "Use the earlier result, or change the query or approach. If you can't make "
                        "progress, answer with what you have and say what is missing."}

    def record(self, name: str, args, result: dict) -> None:
        self.calls.setdefault(self.key(name, args), []).append("error" not in result)


def call_tool_guarded(name: str, args, guard: LoopGuard) -> dict:
    """call_tool plus loop detection. Both agents use this."""
    if blocked := guard.check(name, args):
        blocked["loop_detected"] = True
        return blocked
    result = call_tool(name, args)
    guard.record(name, args, result)
    return result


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
