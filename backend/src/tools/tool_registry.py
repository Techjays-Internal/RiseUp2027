"""A minimal tool registry.

Responsibilities:
- Keep tool definitions (schemas) and map tool names to Python functions.
- Give the LLM the OpenAI-compatible list of tool definitions.
- Validate arguments the model produced (subAPI does not validate them).
- Execute only registered tools and always return a structured result.

The validator supports only the JSON-schema subset our tools use:
object with properties of type string/integer, required, additionalProperties.
"""

import json
import time
from dataclasses import dataclass
from typing import Any, Callable

from config import Settings
from tools.definitions import GET_MUTUAL_FUND_NAV, SEARCH_MUTUAL_FUNDS
from tools.mutual_fund_tools import MutualFundTools


@dataclass
class ToolSpec:
    name: str
    definition: dict
    func: Callable[..., dict]


@dataclass
class ToolExecution:
    """Outcome of one tool execution attempt."""

    name: str
    arguments: Any  # validated dict, or the raw value if validation failed
    result: dict
    latency_ms: float

    @property
    def ok(self) -> bool:
        return bool(self.result.get("ok"))


class ArgumentError(ValueError):
    pass


def _error(error_type: str, message: str) -> dict:
    return {"ok": False, "error": {"type": error_type, "message": message}}


def _validate_arguments(schema: dict, arguments: Any) -> dict:
    """Validate and normalise arguments against a simple JSON schema."""
    if not isinstance(arguments, dict):
        raise ArgumentError("Arguments must be a JSON object.")

    properties = schema.get("properties", {})
    required = schema.get("required", [])

    missing = [name for name in required if name not in arguments]
    if missing:
        raise ArgumentError(f"Missing required argument(s): {', '.join(missing)}.")

    if schema.get("additionalProperties") is False:
        extra = [name for name in arguments if name not in properties]
        if extra:
            raise ArgumentError(f"Unexpected argument(s): {', '.join(extra)}.")

    validated = {}
    for name, value in arguments.items():
        spec = properties.get(name, {})
        if value is None and name not in required:
            continue  # models sometimes send null for optional arguments; treat as omitted
        expected = spec.get("type")
        if expected == "string":
            if not isinstance(value, str) or not value.strip():
                raise ArgumentError(f"'{name}' must be a non-empty string.")
            value = value.strip()
            if "enum" in spec and value not in spec["enum"]:
                raise ArgumentError(f"'{name}' must be one of: {', '.join(spec['enum'])}.")
        elif expected == "integer":
            value = _validate_positive_int(name, value)
        elif expected == "array":
            if not isinstance(value, list):
                raise ArgumentError(f"'{name}' must be a list.")
            if spec.get("items", {}).get("type") == "integer":
                value = [_validate_positive_int(f"{name} item", item) for item in value]
            if "minItems" in spec and len(value) < spec["minItems"]:
                raise ArgumentError(f"'{name}' needs at least {spec['minItems']} items.")
            if "maxItems" in spec and len(value) > spec["maxItems"]:
                raise ArgumentError(f"'{name}' allows at most {spec['maxItems']} items.")
        validated[name] = value
    return validated


def _validate_positive_int(name: str, value: Any) -> int:
    # Models sometimes send numeric codes as strings; accept digit strings.
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    if isinstance(value, bool) or not isinstance(value, int):
        raise ArgumentError(f"'{name}' must be an integer.")
    if value <= 0:
        raise ArgumentError(f"'{name}' must be a positive integer.")
    return value


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolSpec] = {}

    def register(self, definition: dict, func: Callable[..., dict]) -> None:
        name = definition["function"]["name"]
        if name in self._tools:
            raise ValueError(f"Tool '{name}' is already registered.")
        self._tools[name] = ToolSpec(name=name, definition=definition, func=func)

    def has(self, name: str) -> bool:
        return name in self._tools

    @property
    def names(self) -> list[str]:
        return list(self._tools)

    def get_definitions(self) -> list[dict]:
        return [spec.definition for spec in self._tools.values()]

    def execute(self, name: str, raw_arguments: str | None) -> ToolExecution:
        start = time.perf_counter()

        def done(arguments: Any, result: dict) -> ToolExecution:
            latency = round((time.perf_counter() - start) * 1000, 1)
            return ToolExecution(name=name, arguments=arguments, result=result, latency_ms=latency)

        spec = self._tools.get(name)
        if spec is None:
            return done(raw_arguments, _error(
                "unknown_tool",
                f"Tool '{name}' is not available. Available tools: {', '.join(self.names)}.",
            ))

        try:
            parsed = json.loads(raw_arguments) if raw_arguments and raw_arguments.strip() else {}
        except json.JSONDecodeError as exc:
            return done(raw_arguments, _error("invalid_arguments", f"Arguments are not valid JSON: {exc}"))

        try:
            arguments = _validate_arguments(spec.definition["function"]["parameters"], parsed)
        except ArgumentError as exc:
            return done(parsed, _error("invalid_arguments", str(exc)))

        try:
            result = spec.func(**arguments)
        except Exception as exc:  # a tool bug must not crash the agent loop
            return done(arguments, _error("tool_exception", f"{type(exc).__name__}: {exc}"))

        return done(arguments, result)


def build_default_registry(settings: Settings) -> ToolRegistry:
    """Wire the Tuesday tools into a registry."""
    mf_tools = MutualFundTools(settings)
    registry = ToolRegistry()
    registry.register(SEARCH_MUTUAL_FUNDS, mf_tools.search_mutual_funds)
    registry.register(GET_MUTUAL_FUND_NAV, mf_tools.get_mutual_fund_nav)
    return registry


def build_research_registry(settings: Settings) -> ToolRegistry:
    """Wire the Thursday research tools for the LangGraph agent.

    search_mutual_funds is Tuesday's implementation; get_mutual_fund_nav here is the
    history-aware version (GET /mf/{code}); compare_mutual_funds and get_stock_history are new.
    """
    from tools.research_definitions import (
        COMPARE_MUTUAL_FUNDS,
        GET_MUTUAL_FUND_NAV as GET_MUTUAL_FUND_NAV_V2,
        GET_STOCK_HISTORY,
    )
    from tools.research_tools import ResearchTools
    from tools.stock_tools import StockTools

    mf_tools = MutualFundTools(settings)
    research = ResearchTools(settings, mf_tools)
    registry = ToolRegistry()
    registry.register(SEARCH_MUTUAL_FUNDS, mf_tools.search_mutual_funds)
    registry.register(GET_MUTUAL_FUND_NAV_V2, research.get_mutual_fund_nav)
    registry.register(COMPARE_MUTUAL_FUNDS, research.compare_mutual_funds)
    registry.register(GET_STOCK_HISTORY, StockTools(settings).get_stock_history)
    return registry
