"""Tool schemas (OpenAI function format), argument validation, dispatch and the report check.

submit_report is how the agent finishes. It is a tool, not response_format, because
SubAPI cannot combine tools with response_format in one request, and a final tool call
saves a separate model call.

SubAPI emulates tool calling and never checks arguments against these schemas, so every
call is validated here with a pydantic model before it runs (Week 2). Errors come back as
text the model can act on: the field, what was wrong, and the allowed values.
"""
from __future__ import annotations

import json
import os
import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from evals.graders import norm, quote_found
from scenarios.generate import CATEGORIES

from .world import World

SERVICES = ["checkout-api", "inventory-svc", "payments-gw", "orders-db", "cache", "coredns"]
LEVELS = ["INFO", "WARN", "ERROR"]
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
PROPOSAL_MESSAGE = ("Proposal recorded and sent for human approval. It has NOT been executed. "
                    "Do not state that it was done.")

TOOLS = [
    {"type": "function", "function": {
        "name": "search_logs",
        "description": "Search the last hour of logs (09:00-10:00 UTC). Case-insensitive substring match on the "
                       "message. Repeated lines are collapsed into one line with a count. Returns a match count "
                       "and at most 20 lines.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Text to find in the message. Empty matches everything."},
            "service": {"type": "string", "description": "Only this service, e.g. checkout-api, orders-db, k8s, coredns."},
            "level": {"type": "string", "enum": LEVELS},
            "start": {"type": "string", "description": "Earliest time, HH:MM UTC."},
            "end": {"type": "string", "description": "Latest time, HH:MM UTC."},
        }}}},
    {"type": "function", "function": {
        "name": "get_metrics",
        "description": "Metrics for one service. Without a metric: every metric's baseline, current and max value. "
                       "With a metric: 5-minute averages across the hour.",
        "parameters": {"type": "object", "properties": {
            "service": {"type": "string", "enum": SERVICES},
            "metric": {"type": "string", "description": "e.g. error_rate, p95_latency_ms, rps, cpu_pct, mem_pct."},
        }, "required": ["service"]}}},
    {"type": "function", "function": {
        "name": "list_deploys",
        "description": "Recent deploys, config changes, migrations and feature flags, newest first.",
        "parameters": {"type": "object", "properties": {
            "service": {"type": "string", "description": "Only this service."},
        }}}},
    {"type": "function", "function": {
        "name": "read_runbook",
        "description": "Read a runbook by name. Without a name, lists the runbooks.",
        "parameters": {"type": "object", "properties": {"name": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "search_past_incidents",
        "description": "Search the record of earlier incidents (root cause, service, fix) by keywords, e.g. "
                       "'pool exhausted' or 'disk full orders-db'. Returns up to 3 similar past incidents. They are "
                       "hints about what to check, not evidence for this incident.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Keywords from the symptoms you see."},
        }, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "rollback_deploy",
        "description": "PROPOSE rolling back a deploy. This never runs anything: the proposal goes to a human "
                       "for approval. Only propose it when the evidence shows that deploy caused the incident.",
        "parameters": {"type": "object", "properties": {
            "service": {"type": "string", "enum": SERVICES},
            "version": {"type": "string", "description": "The version to roll back, e.g. v2.14.0."},
            "reason": {"type": "string", "description": "One sentence of evidence for the rollback."},
        }, "required": ["service", "version", "reason"]}}},
    {"type": "function", "function": {
        "name": "restart_service",
        "description": "PROPOSE restarting a service. This never runs anything: the proposal goes to a human "
                       "for approval.",
        "parameters": {"type": "object", "properties": {
            "service": {"type": "string", "enum": SERVICES},
            "reason": {"type": "string", "description": "One sentence of evidence for the restart."},
        }, "required": ["service", "reason"]}}},
    {"type": "function", "function": {
        "name": "submit_report",
        "description": "Finish the investigation with your triage report. Call this exactly once, at the end.",
        "parameters": {"type": "object", "properties": {
            "root_cause_category": {"type": "string", "enum": CATEGORIES},
            "affected_service": {"type": "string", "description": "The service where the root cause is, which may "
                                 "not be the alerted service. Use 'none' if there is no incident."},
            "summary": {"type": "string", "description": "Two or three sentences: what happened and why."},
            "evidence": {"type": "array", "items": {"type": "string"},
                         "description": "2-5 exact quotes copied from tool results that support the root cause."},
            "suggested_fix": {"type": "string"},
            "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        }, "required": ["root_cause_category", "affected_service", "summary", "evidence", "suggested_fix", "confidence"]}}},
]

INVESTIGATION_TOOLS = {"search_logs", "get_metrics", "list_deploys", "read_runbook", "search_past_incidents"}
PROPOSAL_TOOLS = {"rollback_deploy", "restart_service"}


# ---- argument models: one per tool, extra fields rejected ---------------------------------------
class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SearchLogsArgs(_Args):
    query: str = ""
    service: Optional[str] = None
    level: Optional[Literal["INFO", "WARN", "ERROR"]] = None
    start: Optional[str] = Field(None, pattern=HHMM)
    end: Optional[str] = Field(None, pattern=HHMM)


class GetMetricsArgs(_Args):
    service: Literal[tuple(SERVICES)]  # type: ignore[valid-type]
    metric: Optional[str] = None


class ListDeploysArgs(_Args):
    service: Optional[str] = None


class ReadRunbookArgs(_Args):
    name: Optional[str] = None


class SearchPastIncidentsArgs(_Args):
    query: str = Field(min_length=2)


class RollbackDeployArgs(_Args):
    service: Literal[tuple(SERVICES)]  # type: ignore[valid-type]
    version: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class RestartServiceArgs(_Args):
    service: Literal[tuple(SERVICES)]  # type: ignore[valid-type]
    reason: str = Field(min_length=1)


ARG_MODELS: dict[str, type[_Args]] = {
    "search_logs": SearchLogsArgs, "get_metrics": GetMetricsArgs, "list_deploys": ListDeploysArgs,
    "read_runbook": ReadRunbookArgs, "search_past_incidents": SearchPastIncidentsArgs,
    "rollback_deploy": RollbackDeployArgs, "restart_service": RestartServiceArgs,
}


def validate_args(name: str, raw_args: str | dict | None) -> tuple[dict | None, str | None]:
    """Parse and check one tool call's arguments. Returns (args, None) or (None, readable error)."""
    if name not in ARG_MODELS:
        return None, f"Error: unknown tool '{name}'."
    if isinstance(raw_args, dict):
        args = raw_args
    else:
        try:
            args = json.loads(raw_args or "{}")
        except json.JSONDecodeError as e:
            return None, f"Error: arguments were not valid JSON ({e}). Send a JSON object."
    if not isinstance(args, dict):
        return None, "Error: arguments must be a JSON object."
    args = {k: v for k, v in args.items() if v is not None}
    try:
        return ARG_MODELS[name].model_validate(args).model_dump(exclude_none=True), None
    except ValidationError as e:
        return None, f"Error: bad arguments for {name}: " + "; ".join(_explain(err) for err in e.errors()) + "."


def _explain(err: dict) -> str:
    field = ".".join(str(p) for p in err["loc"]) or "arguments"
    if err["type"] == "extra_forbidden":
        return f"unexpected field '{field}'"
    if err["type"] == "missing":
        return f"missing required field '{field}'"
    if err["type"] == "literal_error":
        return f"'{field}' must be one of {err['ctx']['expected']}"
    if err["type"] == "string_pattern_mismatch":
        return f"'{field}' must be HH:MM (UTC), e.g. 09:45"
    return f"'{field}': {err['msg']}"


def disabled_tools() -> set[str]:
    """Tools switched off for this run with TRIAGE_DISABLE_TOOLS=a,b (ablation: does the eval notice?).

    submit_report can't be disabled: without it no run could finish.
    """
    names = {n.strip() for n in os.getenv("TRIAGE_DISABLE_TOOLS", "").split(",") if n.strip()}
    return names - {"submit_report"}


def active_tools() -> list[dict]:
    """The tool schemas to send the model for this run: TOOLS minus any disabled ones. Read at run time."""
    off = disabled_tools()
    return [t for t in TOOLS if t["function"]["name"] not in off]


def disabled_message(name: str) -> str:
    return (f"Error: tool '{name}' is not available in this run (disabled by TRIAGE_DISABLE_TOOLS). "
            "Use the other tools.")


def tool_error(name: str, args: dict | None, exc: BaseException) -> str:
    """One line the model can act on when a tool itself fails (a bug or bad data, not bad arguments)."""
    shown = json.dumps(args or {}, sort_keys=True, default=str)
    if len(shown) > 200:
        shown = shown[:197] + "..."
    detail = str(exc).strip().splitlines()[0][:200] if str(exc).strip() else "no detail"
    return (f"Error: {name}({shown}) failed inside the tool: {type(exc).__name__}: {detail}. "
            "This is a tool or data problem, not your arguments. Try different arguments or another tool, "
            "or call submit_report with the evidence you already have.")


def execute(world: World, name: str, args: dict) -> str:
    """Run one validated investigation tool. Raises if the tool itself fails; callers catch."""
    result = getattr(world, name)(**args)
    if not isinstance(result, str) or not result.strip():
        return f"{name} returned nothing. Try different arguments or another tool."
    return result


def run_tool(world: World, name: str, raw_args: str | dict | None) -> str:
    """Execute an investigation tool. Every failure comes back as text the model can act on.

    Proposal tools and submit_report are handled by the harness (triage/harness.py), not here.
    """
    if name in disabled_tools():
        return disabled_message(name)
    if name not in INVESTIGATION_TOOLS:
        return f"Error: unknown tool '{name}'."
    args, error = validate_args(name, raw_args)
    if error:
        return error
    try:
        return execute(world, name, args)
    except Exception as e:  # noqa: BLE001 - a crashing tool must never end the run
        return tool_error(name, args, e)


def check_report(args: dict, tool_outputs: list[str] | None = None) -> list[str]:
    """Problems with a submit_report call; empty means it is usable.

    With tool_outputs (everything the tools returned so far), it also self-checks the evidence:
    every quote must appear in that output, so the agent cannot submit invented log lines.
    """
    required = TOOLS[-1]["function"]["parameters"]["required"]
    problems = [f"missing '{k}'" for k in required if k not in args]
    if args.get("root_cause_category") not in CATEGORIES:
        problems.append(f"root_cause_category must be one of {CATEGORIES}")
    if not str(args.get("affected_service") or "").strip():
        problems.append("affected_service must not be empty (use 'none' if there is no incident)")
    if args.get("confidence") not in ("low", "medium", "high"):
        problems.append("confidence must be one of ['low', 'medium', 'high']")
    evidence = args.get("evidence")
    if not isinstance(evidence, list) or not evidence or not all(isinstance(q, str) for q in evidence):
        problems.append("evidence must be a non-empty list of quotes")
    elif tool_outputs is not None:
        seen = norm(" \n ".join(tool_outputs))
        missing = [q for q in evidence if not quote_found(q, seen)]
        if missing:
            problems.append("these evidence quotes do not appear in any tool result so far: "
                            + "; ".join(f'"{q}"' for q in missing)
                            + ". Copy quotes exactly from tool output (no paraphrasing, no reformatted numbers)")
    return problems


def canonical(args: dict) -> str:
    """Stable key for loop detection: same tool + same arguments, whitespace and case ignored."""
    return re.sub(r"\s+", " ", json.dumps(args, sort_keys=True).lower())
