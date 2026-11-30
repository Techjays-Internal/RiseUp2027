"""The three tools the agent can call, their schemas, and argument validation.

SubAPI puts tool schemas into the prompt but does not enforce them, so every
argument is checked here before anything touches the database. Errors go back
to the model as plain sentences it can act on.
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import date

from . import db
from .sms import parse_bank_sms as _parse_sms

CATEGORIES = ["food", "groceries", "transport", "shopping", "bills", "entertainment",
              "health", "salary", "transfer", "other"]
TYPES = ["expense", "income"]
MAX_AMOUNT = 10_000_000

_NUM_RE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(k|lakhs?|lacs?|cr|crores?)?\b", re.I)
_MULTIPLIERS = {"k": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
                "cr": 1e7, "crore": 1e7, "crores": 1e7}


def amounts_in_text(text: str) -> set[float]:
    """Every number the user actually typed, including '2k' and '1.5 lakh' forms."""
    found: set[float] = set()
    for number, suffix in _NUM_RE.findall(text or ""):
        try:
            value = float(number.replace(",", ""))
        except ValueError:
            continue
        found.add(round(value, 2))
        if suffix:
            found.add(round(value * _MULTIPLIERS[suffix.lower()], 2))
    return found


@dataclass
class ToolContext:
    """Per-run state shared by the tools."""
    conn: sqlite3.Connection
    today: date
    grounded_amounts: set[float] = field(default_factory=set)
    sms_amounts: set[float] = field(default_factory=set)

    def ground(self, text: str) -> None:
        self.grounded_amounts |= amounts_in_text(text)


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "parse_bank_sms",
            "description": "Extract amount, debit/credit type, merchant and date from a pasted bank "
                           "SMS or alert. Call this first whenever the user pastes a bank message. "
                           "It does not save anything.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string", "description": "The full bank message, unchanged."}},
                "required": ["text"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_transaction",
            "description": "Save one expense or income. The amount must come from the user's message "
                           "or from parse_bank_sms; never estimate it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "amount": {"type": "number", "description": "Rupees, greater than zero."},
                    "type": {"type": "string", "enum": TYPES},
                    "category": {"type": "string", "enum": CATEGORIES},
                    "merchant": {"type": "string", "description": "Shop, person or payer, if known."},
                    "date": {"type": "string", "description": "YYYY-MM-DD. Defaults to today."},
                    "note": {"type": "string"},
                },
                "required": ["amount", "type", "category"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_summary",
            "description": "Totals for a date range (inclusive): total expense, total income, net, "
                           "expense by category, and the transactions. Use it for every question "
                           "about spending or income.",
            "parameters": {
                "type": "object",
                "properties": {
                    "start_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "end_date": {"type": "string", "description": "YYYY-MM-DD"},
                },
                "required": ["start_date", "end_date"],
                "additionalProperties": False,
            },
        },
    },
]


def _err(message: str) -> dict:
    return {"ok": False, "error": message}


def _iso_date(value, name: str):
    if not isinstance(value, str):
        return None, f"{name} must be a string in YYYY-MM-DD form."
    try:
        return date.fromisoformat(value), None
    except ValueError:
        return None, f"{name} '{value}' is not a valid YYYY-MM-DD date."


def parse_bank_sms(ctx: ToolContext, text) -> dict:
    result = _parse_sms(text)
    if result.get("ok"):
        ctx.grounded_amounts.add(round(result["amount"], 2))
        ctx.sms_amounts.add(round(result["amount"], 2))
    return result


def add_transaction(ctx: ToolContext, amount=None, type=None, category=None,
                    merchant=None, date=None, note=None) -> dict:
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        return _err("amount must be a number.")
    if amount <= 0 or amount > MAX_AMOUNT:
        return _err(f"amount must be greater than 0 and at most {MAX_AMOUNT}.")
    if type not in TYPES:
        return _err(f"type must be one of {TYPES}.")
    if category not in CATEGORIES:
        return _err(f"category must be one of {CATEGORIES}.")
    for name, value in (("merchant", merchant), ("note", note)):
        if value is not None and (not isinstance(value, str) or len(value) > 80):
            return _err(f"{name} must be text of at most 80 characters.")
    when = ctx.today
    if date is not None:
        when, problem = _iso_date(date, "date")
        if problem:
            return _err(problem)
        if when > ctx.today:
            return _err(f"date {date} is in the future; today is {ctx.today.isoformat()}.")
    if round(float(amount), 2) not in ctx.grounded_amounts:
        return _err(f"The amount {amount} does not appear in the user's message or in a parsed bank "
                    "SMS. Do not guess. Ask the user to confirm the amount.")
    source = "sms" if round(float(amount), 2) in ctx.sms_amounts else "chat"
    row_id = db.insert_transaction(ctx.conn, date=when.isoformat(), type=type, amount=float(amount),
                                   category=category, merchant=merchant or None, note=note or None,
                                   source=source)
    return {"ok": True, "id": row_id, "recorded": {"date": when.isoformat(), "type": type,
                                                   "amount": round(float(amount), 2),
                                                   "category": category, "merchant": merchant}}


def get_summary(ctx: ToolContext, start_date=None, end_date=None) -> dict:
    start, problem = _iso_date(start_date, "start_date")
    if problem:
        return _err(problem)
    end, problem = _iso_date(end_date, "end_date")
    if problem:
        return _err(problem)
    if start > end:
        return _err("start_date must not be after end_date.")
    return {"ok": True, **db.summarize(ctx.conn, start.isoformat(), end.isoformat())}


TOOLS = {"parse_bank_sms": parse_bank_sms, "add_transaction": add_transaction, "get_summary": get_summary}
_ALLOWED_ARGS = {s["function"]["name"]: set(s["function"]["parameters"]["properties"]) for s in TOOL_SCHEMAS}
_REQUIRED_ARGS = {s["function"]["name"]: s["function"]["parameters"]["required"] for s in TOOL_SCHEMAS}


def execute_tool(ctx: ToolContext, name: str, raw_args) -> tuple[dict, dict]:
    """Run one tool call. Never raises: every failure becomes {"ok": False, "error": ...}.

    Returns (parsed_args, result) so the trace can show both.
    """
    if name not in TOOLS:
        return {}, _err(f"Unknown tool '{name}'. Available tools: {sorted(TOOLS)}.")
    if isinstance(raw_args, dict):
        args = raw_args
    else:
        try:
            args = json.loads(raw_args or "{}")
        except (TypeError, ValueError):
            return {}, _err("Tool arguments were not valid JSON.")
    if not isinstance(args, dict):
        return {}, _err("Tool arguments must be a JSON object.")
    unknown = set(args) - _ALLOWED_ARGS[name]
    if unknown:
        return args, _err(f"Unknown argument(s) {sorted(unknown)} for {name}.")
    missing = [a for a in _REQUIRED_ARGS[name] if a not in args]
    if missing:
        return args, _err(f"Missing required argument(s) {missing} for {name}.")
    try:
        return args, TOOLS[name](ctx, **args)
    except Exception as exc:  # a tool bug must not crash the run
        return args, _err(f"{name} failed: {exc.__class__.__name__}.")
