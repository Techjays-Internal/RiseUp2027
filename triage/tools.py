"""Tool schemas (OpenAI function format) and dispatch.

submit_report is how the agent finishes. It is a tool, not response_format, because
SubAPI cannot combine tools with response_format in one request, and a final tool call
saves a separate model call.
"""
from __future__ import annotations

import json

from scenarios.generate import CATEGORIES

from .world import World

SERVICES = ["checkout-api", "inventory-svc", "payments-gw", "orders-db", "cache", "coredns"]

TOOLS = [
    {"type": "function", "function": {
        "name": "search_logs",
        "description": "Search the last hour of logs (09:00-10:00 UTC). Case-insensitive substring match on the "
                       "message. Returns a match count and at most the last 20 matching lines.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Text to find in the message. Empty matches everything."},
            "service": {"type": "string", "description": "Only this service, e.g. checkout-api, orders-db, k8s, coredns."},
            "level": {"type": "string", "enum": ["INFO", "WARN", "ERROR"]},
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

INVESTIGATION_TOOLS = {"search_logs", "get_metrics", "list_deploys", "read_runbook"}


def run_tool(world: World, name: str, raw_args: str) -> str:
    """Execute an investigation tool. Errors come back as text the model can act on."""
    try:
        args = json.loads(raw_args or "{}")
    except json.JSONDecodeError as e:
        return f"Error: arguments were not valid JSON ({e}). Send a JSON object."
    if not isinstance(args, dict):
        return "Error: arguments must be a JSON object."
    if name not in INVESTIGATION_TOOLS:
        return f"Error: unknown tool '{name}'."
    try:
        return getattr(world, name)(**args)
    except TypeError as e:  # unexpected or missing argument
        return f"Error: bad arguments for {name}: {e}."


def check_report(args: dict) -> list[str]:
    """Problems with a submit_report call; empty means it is usable. Week 2: replace with a schema validator."""
    required = TOOLS[-1]["function"]["parameters"]["required"]
    problems = [f"missing '{k}'" for k in required if k not in args]
    if args.get("root_cause_category") not in CATEGORIES:
        problems.append(f"root_cause_category must be one of {CATEGORIES}")
    if not isinstance(args.get("evidence"), list) or not args.get("evidence"):
        problems.append("evidence must be a non-empty list of quotes")
    return problems
