from typing import Any

from jsonschema import Draft202012Validator

from pepsight.harness import faults
from pepsight.tools.glossary import GLOSSARY_TOOL_SCHEMA, get_business_glossary
from pepsight.tools.results import ToolResult
from pepsight.tools.sql_tools import SQL_TOOL_SCHEMAS, list_tables, run_query

TOOL_SCHEMAS: list[dict[str, Any]] = [*SQL_TOOL_SCHEMAS, GLOSSARY_TOOL_SCHEMA]

_VALIDATORS = {
    schema["function"]["name"]: Draft202012Validator(schema["function"]["parameters"])
    for schema in TOOL_SCHEMAS
}


def validate_arguments(name: str, tool_input: Any) -> str | None:
    validator = _VALIDATORS.get(name)
    if validator is None:
        return f"Unknown tool '{name}'. Available tools: {', '.join(sorted(_VALIDATORS))}."
    problems = sorted(validator.iter_errors(tool_input), key=lambda e: list(e.path))
    if not problems:
        return None
    details = "; ".join(_describe(problem) for problem in problems)
    return f"Invalid arguments for {name}: {details}."


def _describe(problem: Any) -> str:
    where = ".".join(str(part) for part in problem.path)
    return f"'{where}' {problem.message}" if where else problem.message


def execute_tool(conn: Any, name: str, tool_input: Any) -> ToolResult:
    problem = validate_arguments(name, tool_input)
    if problem:
        return ToolResult(problem, is_error=True)
    fault = faults.active_fault()
    try:
        if fault and name == faults.FAULTED_TOOL:
            return faults.faulty_result(fault, lambda: _dispatch(conn, name, tool_input))
        return _dispatch(conn, name, tool_input)
    except Exception as error:
        return ToolResult(
            f"The {name} tool failed unexpectedly ({type(error).__name__}: {error}). "
            "Try a different approach or tell the user what could not be done.",
            is_error=True,
        )


def _dispatch(conn: Any, name: str, tool_input: dict) -> ToolResult:
    if name == "list_tables":
        return list_tables(conn)
    if name == "run_query":
        return run_query(conn, tool_input["sql"])
    return get_business_glossary()
