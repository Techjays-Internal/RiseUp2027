from typing import Any

import psycopg

from pepsight.tools.glossary import GLOSSARY_TOOL_SCHEMA, get_business_glossary
from pepsight.tools.results import ToolResult
from pepsight.tools.sql_tools import SQL_TOOL_SCHEMAS, list_tables, run_query

TOOL_SCHEMAS: list[dict[str, Any]] = [*SQL_TOOL_SCHEMAS, GLOSSARY_TOOL_SCHEMA]


def execute_tool(conn: psycopg.Connection, name: str, tool_input: dict) -> ToolResult:
    if name == "list_tables":
        return list_tables(conn)
    if name == "run_query":
        sql = tool_input.get("sql")
        if not isinstance(sql, str):
            return ToolResult("Missing required string argument 'sql'.", is_error=True)
        return run_query(conn, sql)
    if name == "get_business_glossary":
        return get_business_glossary()
    return ToolResult(f"Unknown tool '{name}'.", is_error=True)
