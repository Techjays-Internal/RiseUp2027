"""Tools the model can choose between when the family asks a question (D-043).

Each tool has a declared JSON schema (sent to the model) and a pydantic model that validates the
arguments before running, because SubAPI passes schemas to the model but does not enforce them.
All tools are read-only: the model can look things up, never change the elder's record or escalate.
"""

import json
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from . import trace
from .ladder import WEEKDAYS, day_label


class WeekArgs(BaseModel, extra="forbid"):
    days: int = Field(7, ge=1, le=14)


class DayArgs(BaseModel, extra="forbid"):
    day: Literal["today", "yesterday", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class NoArgs(BaseModel, extra="forbid"):
    pass


SPECS = [
    {"type": "function", "function": {
        "name": "get_week_history",
        "description": "The elder's recent days: medicine status (taken, missed, unknown) and symptoms per day.",
        "parameters": {"type": "object", "properties": {
            "days": {"type": "integer", "minimum": 1, "maximum": 14,
                     "description": "How many recent days to return (default 7)."}},
            "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "get_day",
        "description": "One day's record: medicine status and symptoms.",
        "parameters": {"type": "object", "properties": {
            "day": {"type": "string", "enum": ["today", "yesterday", *WEEKDAYS],
                    "description": "Which day: today, yesterday or a weekday name."}},
            "required": ["day"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "get_alerts",
        "description": "What the agent has already escalated: symptoms the family was alerted about, "
                       "and whether a doctor visit was suggested.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}},
]
ARGS = {"get_week_history": WeekArgs, "get_day": DayArgs, "get_alerts": NoArgs}


def _record(d: dict) -> dict:
    return {"day": day_label(d["day"]), "medicine": d["dose"], "symptoms": d["symptoms"]}


def run(name: str, raw_args: str | dict, state: dict, today: int) -> str:
    """Validate the arguments, run the tool on the elder's state, return a JSON string for the model."""
    with trace.span("tool", name, args=raw_args) as out:
        try:
            args = ARGS[name].model_validate(json.loads(raw_args) if isinstance(raw_args, str) else raw_args)
        except KeyError:
            result = {"error": f"unknown tool {name}"}
        except (ValidationError, json.JSONDecodeError) as e:
            result = {"error": f"invalid arguments: {e.__class__.__name__}"}
        else:
            history = sorted(state.get("history", []), key=lambda d: d["day"])
            if name == "get_week_history":
                result = {"days": [_record(d) for d in history if today - args.days < d["day"] <= today]}
            elif name == "get_day":
                if args.day in ("today", "yesterday"):
                    target = today if args.day == "today" else today - 1
                    match = [d for d in history if d["day"] == target]
                else:
                    match = [d for d in history if day_label(d["day"]).startswith(args.day)][-1:]
                result = _record(match[0]) if match else {"day": args.day, "note": "no check-in recorded"}
            else:
                result = {"alerted_about": state.get("alerted", []),
                          "doctor_suggested": state.get("doctor_suggested", False)}
        out["result"] = result
        return json.dumps(result)
