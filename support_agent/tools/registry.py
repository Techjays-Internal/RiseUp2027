"""Tool registry: shared tools + every skill's tools, their JSON schemas, and the single traced entry point."""

from __future__ import annotations

import json
from typing import Any

from pydantic import ValidationError

from ..observability.tracing import Timer
from ..skills import SKILLS, tool_owner
from . import handlers
from .schemas import EscalateArgs, OrderArgs, VerifyArgs
from .session import Session
from .spec import ToolSpec

SHARED: tuple[ToolSpec, ...] = (
    ToolSpec("verify_customer", "Verify the customer's identity with their email and the last 4 digits "
             "of their phone number. Must succeed before any order tool. Returns their order list.",
             VerifyArgs, handlers.verify_customer),
    ToolSpec("get_order", "Get one order's details for the verified customer: product, amount, "
             "delivery date, days since delivery, opened or not, stock, and any existing resolution.",
             OrderArgs, handlers.get_order),
    ToolSpec("load_skill", "Load a skill to get its instructions and tools. Do this before helping with "
             "a request that an active skill does not cover.", handlers.LoadSkillArgs, handlers.load_skill),
    ToolSpec("escalate", "Hand the case to a human support specialist. Always allowed, with or without an "
             "order. Use for requests no skill covers, or when a skill's rules say to.",
             EscalateArgs, handlers.escalate, writes=True, confirm=False),
)
SHARED_NAMES = [t.name for t in SHARED]


def _all_tools() -> dict[str, ToolSpec]:
    tools: dict[str, ToolSpec] = {}
    for spec in [*SHARED, *(t for s in SKILLS.values() for t in s.tools)]:
        if spec.name in tools:
            raise RuntimeError(f"Duplicate tool name '{spec.name}'")
        tools[spec.name] = spec
    return tools


TOOLS: dict[str, ToolSpec] = _all_tools()
OWNER = tool_owner()


def available_tools(active_skills: list[str]) -> list[str]:
    """Shared tools plus the tools of the active skills: what the model may call right now."""
    return SHARED_NAMES + [t.name for name in active_skills for t in SKILLS[name].tools]


def openai_schemas(names: list[str] | None = None) -> list[dict]:
    """OpenAI-style function schemas for the chosen tools."""
    out = []
    for spec in (TOOLS[n] for n in (names or list(TOOLS))):
        params = spec.args.model_json_schema()
        params.pop("title", None)
        for prop in params.get("properties", {}).values():
            prop.pop("title", None)
        out.append({"type": "function", "function": {
            "name": spec.name, "description": spec.description, "parameters": params}})
    return out


def _not_available(name: str, allowed: list[str] | None) -> dict:
    if name in OWNER and (allowed is None or "load_skill" in allowed):  # skill exists, not loaded
        return handlers.error(f"'{name}' belongs to the '{OWNER[name]}' skill, which is not loaded. "
                              f"Call load_skill with name '{OWNER[name]}' first.")
    return handlers.error(f"Unknown tool '{name}'. Available: {', '.join(allowed or TOOLS)}.")


FREE_TEXT = {"note"}  # ignored when matching a confirmed call to its proposal

NEEDS_CONFIRMATION = ("Not done yet: nothing has changed (P3, confirm before acting). Tell the customer exactly "
                      "what you will do and ask them to confirm. After they say yes, call {name} again with "
                      "the same arguments to carry it out.")


def _confirm_gate(s: Session, spec: ToolSpec, args: Any) -> dict | None:
    """P3 in code: a write's first call only prepares it; the same call runs in a later customer turn."""
    if not (s.confirm_writes and spec.writes and spec.confirm):
        return None
    key = spec.name + json.dumps(args.model_dump(exclude=FREE_TEXT), sort_keys=True, default=str)
    if s.proposals.get(key, s.turn) < s.turn:
        del s.proposals[key]
        return None
    s.proposals[key] = s.turn
    return {"ok": False, "needs_confirmation": True,
            "proposed": {"tool": spec.name, "args": args.model_dump(exclude=FREE_TEXT)},
            "error": NEEDS_CONFIRMATION.format(name=spec.name)}


def call_tool(s: Session, name: str, raw_args: Any, allowed: list[str] | None = None) -> dict:
    """Validate, run and trace one tool call. Always returns a dict; never raises."""
    if isinstance(raw_args, str):
        try:
            raw_args = json.loads(raw_args or "{}")
        except json.JSONDecodeError:
            raw_args = {"_unparsed": raw_args}
    with Timer() as t:
        if name not in TOOLS or (allowed is not None and name not in allowed):
            result = _not_available(name, allowed)
        else:
            spec = TOOLS[name]
            try:
                args = spec.args.model_validate(raw_args)
                result = _confirm_gate(s, spec, args) or spec.fn(s, args)
            except ValidationError as e:
                problems = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
                result = handlers.error(f"Invalid arguments for {name}: {problems}. Fix them and try again.")
            except Exception as e:  # a tool bug must not crash the conversation
                result = handlers.error(f"{name} failed unexpectedly ({type(e).__name__}). "
                                        "Apologise and offer to escalate to a human.")
    s.tracer.tool_call(name=name, args=raw_args, result=result, ok=bool(result.get("ok")),
                       latency_ms=t.ms)
    return result
