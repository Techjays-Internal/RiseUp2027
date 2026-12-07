"""A minimal tool registry.

Responsibilities:
- Keep tool definitions (schemas) and map tool names to Python functions.
- Give the LLM the OpenAI-compatible list of tool definitions.
- Validate arguments the model produced (subAPI does not validate them).
- Execute only registered tools and always return a structured result.

The validator supports only the JSON-schema subset our tools use: an object with
properties of type string (minLength, maxLength, pattern, enum), integer (minimum,
maximum) and array of integers (minItems, maxItems, item bounds), plus required and
additionalProperties.

Every error result has the same shape (Week 2 Day 2):
    {"ok": False, "error": {"type", "message", "category", "retryable", ["argument"], ["attempts"]}}
`category` separates validation, provider, timeout, rate_limit, data, configuration,
guardrail and internal errors; `retryable` says whether the failure was transient.
Tools keep returning plain {"type", "message"} errors; the registry adds the rest.
"""

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from config import Settings
from services.retry import collect_attempts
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
    validation: str = "not_run"        # passed | failed | not_run (unknown tool, blocked call)
    validation_ms: float = 0.0
    attempts: list[dict] = field(default_factory=list)  # provider HTTP attempts (services/retry.py)
    cache: str = "not_used"            # hit | miss | not_used (no run control, or rejected before lookup)

    @property
    def ok(self) -> bool:
        return bool(self.result.get("ok"))

    @property
    def error_category(self) -> str | None:
        return None if self.ok else self.result.get("error", {}).get("category")


class ArgumentError(ValueError):
    def __init__(self, message: str, argument: str | None = None):
        super().__init__(message)
        self.argument = argument


# Largest raw JSON argument string accepted from the model; our tools need well under 1 KB.
MAX_ARGUMENT_CHARS = 2000
_TOOL_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")

ERROR_CATEGORIES = {
    "invalid_arguments": "validation",
    "unknown_tool": "validation",
    "timeout": "timeout",
    "rate_limited": "rate_limit",
    "connection_error": "provider",
    "http_error": "provider",
    "unexpected_response": "provider",
    "empty_response": "provider",
    "not_found": "data",
    "invalid_symbol": "data",
    "insufficient_data": "data",
    "not_configured": "configuration",
    "repeated_call_blocked": "guardrail",
    "tool_limit_exceeded": "guardrail",
    "stock_limit_exceeded": "guardrail",
    "repeated_call": "guardrail",
    "run_budget_exceeded": "guardrail",
    "run_deadline_exceeded": "timeout",
    "tool_exception": "internal",
}


def _error(error_type: str, message: str, **extra) -> dict:
    return {"ok": False, "error": {"type": error_type, "message": message, **extra}}


def _is_retryable(error_type: str, attempts: list[dict]) -> bool:
    """Transient failures: timeouts, connection errors, rate limits and HTTP 5xx."""
    if error_type in ("timeout", "connection_error", "rate_limited"):
        return True
    if error_type == "http_error" and attempts:
        status = attempts[-1].get("status_code")
        return status is not None and status >= 500
    return False


def enrich_error(result: dict, attempts: list[dict] | None = None) -> dict:
    """Return a copy of an error result with category, retryable and attempt count added."""
    if not isinstance(result, dict) or result.get("ok") or not isinstance(result.get("error"), dict):
        return result
    error = dict(result["error"])
    error_type = error.get("type", "")
    error.setdefault("category", ERROR_CATEGORIES.get(error_type, "internal"))
    error.setdefault("retryable", _is_retryable(error_type, attempts or []))
    if attempts:
        error.setdefault("attempts", len(attempts))
    return {**result, "error": error}


def _validate_arguments(schema: dict, arguments: Any) -> dict:
    """Validate and normalise arguments against a simple JSON schema."""
    if not isinstance(arguments, dict):
        raise ArgumentError("Arguments must be a JSON object.")

    properties = schema.get("properties", {})
    required = schema.get("required", [])

    missing = [name for name in required if name not in arguments]
    if missing:
        raise ArgumentError(f"Missing required argument(s): {', '.join(missing)}.", missing[0])

    if schema.get("additionalProperties") is False:
        extra = [str(name)[:40] for name in arguments if name not in properties]
        if extra:
            raise ArgumentError(f"Unexpected argument(s): {', '.join(extra)}.", extra[0])

    validated = {}
    for name, value in arguments.items():
        spec = properties.get(name, {})
        if value is None and name not in required:
            continue  # models sometimes send null for optional arguments; treat as omitted
        expected = spec.get("type")
        if expected == "string":
            value = _validate_string(name, value, spec)
        elif expected == "integer":
            value = _validate_integer(name, value, spec)
        elif expected == "array":
            if not isinstance(value, list):
                raise ArgumentError(f"'{name}' must be a list.", name)
            if "minItems" in spec and len(value) < spec["minItems"]:
                raise ArgumentError(f"'{name}' needs at least {spec['minItems']} items.", name)
            if "maxItems" in spec and len(value) > spec["maxItems"]:
                raise ArgumentError(f"'{name}' allows at most {spec['maxItems']} items.", name)
            item_spec = spec.get("items", {})
            if item_spec.get("type") == "integer":
                value = [_validate_integer(f"{name} item", item, item_spec, argument=name) for item in value]
        validated[name] = value
    return validated


def _validate_string(name: str, value: Any, spec: dict) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ArgumentError(f"'{name}' must be a non-empty string.", name)
    value = value.strip()
    if "minLength" in spec and len(value) < spec["minLength"]:
        raise ArgumentError(f"'{name}' must be at least {spec['minLength']} characters.", name)
    if "maxLength" in spec and len(value) > spec["maxLength"]:
        raise ArgumentError(f"'{name}' must be at most {spec['maxLength']} characters (got {len(value)}).", name)
    if "enum" in spec and value not in spec["enum"]:
        raise ArgumentError(f"'{name}' must be one of: {', '.join(spec['enum'])}.", name)
    if "pattern" in spec and not re.fullmatch(spec["pattern"], value):
        hint = spec.get("description") or f"pattern {spec['pattern']}"
        raise ArgumentError(f"'{name}' has an invalid format (expected: {hint}).", name)
    return value


def _validate_integer(name: str, value: Any, spec: dict | None = None, argument: str | None = None) -> int:
    argument = argument or name
    spec = spec or {}
    # Models sometimes send numeric codes as strings ("102000") or floats (102000.0); accept both.
    if isinstance(value, str) and value.strip().isdigit():
        value = int(value.strip())
    elif isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ArgumentError(f"'{name}' must be an integer.", argument)
    if value <= 0:
        raise ArgumentError(f"'{name}' must be a positive integer.", argument)
    if "minimum" in spec and value < spec["minimum"]:
        raise ArgumentError(f"'{name}' must be at least {spec['minimum']}.", argument)
    if "maximum" in spec and value > spec["maximum"]:
        raise ArgumentError(f"'{name}' must be at most {spec['maximum']}.", argument)
    return value


def _validate_positive_int(name: str, value: Any) -> int:
    """Kept for compatibility with Week 1 callers."""
    return _validate_integer(name, value)


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, ToolSpec] = {}

    def register(self, definition: dict, func: Callable[..., dict]) -> None:
        """Allowlist one tool. Only registered (definition, function) pairs can ever run."""
        function = definition.get("function", {}) if isinstance(definition, dict) else {}
        name = function.get("name")
        if not isinstance(name, str) or not _TOOL_NAME.match(name):
            raise ValueError(f"Invalid tool name: {name!r}.")
        if function.get("parameters", {}).get("type") != "object":
            raise ValueError(f"Tool '{name}' must declare an object parameter schema.")
        if not callable(func):
            raise ValueError(f"Tool '{name}' must be callable.")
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

    def execute(self, name: str, raw_arguments: str | None, control=None) -> ToolExecution:
        """Validate and run one tool call. Never raises; errors come back as structured results.

        `control` (agent/run_control.RunControl, optional) adds per-run execution control after
        validation: control.admit() (deadline and tool-call limits), then the per-run cache of
        successful results. Without it the behaviour is exactly Week 1/Day 2 (raw loop).
        """
        start = time.perf_counter()
        validation, validation_ms, attempts, cache = "not_run", 0.0, [], "not_used"

        def done(arguments: Any, result: dict) -> ToolExecution:
            latency = round((time.perf_counter() - start) * 1000, 1)
            return ToolExecution(name=name, arguments=arguments, result=enrich_error(result, attempts),
                                 latency_ms=latency, validation=validation, validation_ms=validation_ms,
                                 attempts=attempts, cache=cache)

        spec = self._tools.get(name) if isinstance(name, str) else None
        if spec is None:
            shown = str(name)[:64]
            return done(raw_arguments, _error(
                "unknown_tool",
                f"Tool '{shown}' is not available. Available tools: {', '.join(self.names)}.",
            ))

        validation = "failed"
        if raw_arguments is not None and not isinstance(raw_arguments, str):
            validation_ms = round((time.perf_counter() - start) * 1000, 3)
            return done(str(raw_arguments)[:200], _error("invalid_arguments", "Arguments must be a JSON string."))
        if raw_arguments and len(raw_arguments) > MAX_ARGUMENT_CHARS:
            validation_ms = round((time.perf_counter() - start) * 1000, 3)
            return done(raw_arguments[:200] + "...", _error(
                "invalid_arguments", f"Arguments are too long ({len(raw_arguments)} characters; "
                                     f"the limit is {MAX_ARGUMENT_CHARS})."))
        try:
            parsed = json.loads(raw_arguments) if raw_arguments and raw_arguments.strip() else {}
        except json.JSONDecodeError as exc:
            validation_ms = round((time.perf_counter() - start) * 1000, 3)
            return done(raw_arguments, _error("invalid_arguments", f"Arguments are not valid JSON: {exc.msg}."))

        try:
            arguments = _validate_arguments(spec.definition["function"]["parameters"], parsed)
        except ArgumentError as exc:
            validation_ms = round((time.perf_counter() - start) * 1000, 3)
            extra = {"argument": exc.argument} if exc.argument else {}
            return done(parsed, _error("invalid_arguments", str(exc), **extra))
        validation = "passed"
        validation_ms = round((time.perf_counter() - start) * 1000, 3)

        if control is not None:
            rejection = control.admit(name, arguments)  # limits and deadline apply to cache hits too
            if rejection is not None:
                return done(arguments, rejection)
            cached = control.cache_get(name, arguments)
            cache = "hit" if cached is not None else "miss"
            if cached is not None:
                return done(arguments, cached)

        try:
            with collect_attempts() as attempts:
                result = spec.func(**arguments)
        except Exception as exc:  # a tool bug must not crash the agent loop
            return done(arguments, _error("tool_exception", f"{type(exc).__name__}: {str(exc)[:200]}"))
        if not isinstance(result, dict) or "ok" not in result:
            return done(arguments, _error("tool_exception", "The tool returned an unexpected result shape."))

        if control is not None:
            control.cache_put(name, arguments, result)  # stores successful results only
        return done(arguments, result)


class FailedCallGuard:
    """Stops the agent from repeating a tool call that already failed in the same run.

    Calls are identified by tool name + canonical JSON arguments. A call that failed with a
    permanent error (validation, not found, ...) is never re-run. A call that failed with a
    transient error has already been retried inside the provider client, so the model may
    repeat it once more; after that it is blocked as well. Successful calls are not affected.
    """

    MAX_TRANSIENT_FAILURES = 2

    def __init__(self):
        self._failures: dict[str, dict] = {}

    @staticmethod
    def _key(name: str, raw_arguments: str | None) -> str:
        try:
            canonical = json.dumps(json.loads(raw_arguments or "{}"), sort_keys=True, separators=(",", ":"))
        except (TypeError, ValueError):
            canonical = (raw_arguments or "").strip()
        return f"{name}|{canonical}"

    def check(self, name: str, raw_arguments: str | None) -> ToolExecution | None:
        """Return a blocked ToolExecution if this exact call must not run again, else None."""
        previous = self._failures.get(self._key(name, raw_arguments))
        if not previous:
            return None
        if previous["retryable"] and previous["count"] < self.MAX_TRANSIENT_FAILURES:
            return None
        result = enrich_error(_error(
            "repeated_call_blocked",
            f"This exact {name} call already failed in this run ({previous['type']}: {previous['message']}). "
            "It was not run again. Use different arguments, or tell the user this data could not be retrieved.",
            previous_error=previous["type"],
        ))
        return ToolExecution(name=name, arguments=raw_arguments, result=result, latency_ms=0.0)

    def record(self, name: str, raw_arguments: str | None, execution: ToolExecution) -> None:
        if execution.ok:
            return
        if execution.result.get("error", {}).get("type") == "repeated_call":
            return  # repeats of a *successful* call belong to RunControl's loop detection, not this guard
        key = self._key(name, raw_arguments)
        error = execution.result.get("error", {})
        entry = self._failures.setdefault(key, {"count": 0})
        if error.get("type") == "repeated_call_blocked":
            entry["count"] += 1  # keep the original failure as the reason
            return
        entry.update(count=entry["count"] + 1, type=error.get("type"), message=str(error.get("message", ""))[:160],
                     retryable=bool(error.get("retryable")))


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
