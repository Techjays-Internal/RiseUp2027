"""Agent tools: plain functions + OpenAI-style JSON schemas + a dispatcher.

The dispatcher checks arguments itself because some endpoints (SubAPI) put the
schema in the prompt without validating what the model sends back.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pdfplumber

from . import config, db, faults
from .policy import DECISIONS, MONEY_EPS, REASON_CODES, REJECT_CODES
from .resilience import backoff_s


class ToolError(Exception):
    """An error the model can act on (bad input, missing record)."""


def read_invoice(path: str) -> dict:
    p = Path(path)
    p = (p if p.is_absolute() else config.PROJECT_ROOT / p).resolve()
    if config.INVOICE_DIR.resolve() not in p.parents:
        raise ToolError("path must point to a file inside data/invoices/; use the path given in the task")
    if not p.is_file():
        raise ToolError(f"no invoice file at {path}; use the exact path given in the task")
    with pdfplumber.open(p) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    return {"path": str(p.relative_to(config.PROJECT_ROOT)), "text": text}


def lookup_vendor(tax_id: str | None = None, name: str | None = None,
                  invoice_number: str | None = None) -> dict:
    if not (tax_id or name):
        raise ToolError("give tax_id or name: the tax ID printed on the invoice is preferred, "
                        "the vendor name is the fallback")
    with db.connect_ro() as conn:
        rows = []
        if tax_id:
            rows = conn.execute(
                "SELECT * FROM vendors WHERE upper(replace(tax_id, ' ', '')) = upper(replace(?, ' ', ''))",
                (tax_id,)).fetchall()
        if not rows and name:
            rows = conn.execute("SELECT * FROM vendors WHERE lower(name) LIKE ? LIMIT 5",
                                (f"%{name.strip().lower()}%",)).fetchall()
        matches = []
        for row in rows:
            open_pos = [r["po_number"] for r in conn.execute(
                "SELECT po_number FROM purchase_orders WHERE vendor_id = ? AND status = 'open' "
                "ORDER BY po_number", (row["vendor_id"],))]
            match = {**dict(row), "open_purchase_orders": open_pos}
            if invoice_number:
                match["duplicate_invoices"] = [dict(r) for r in conn.execute(
                    "SELECT invoice_number, invoice_date, total, po_number, status "
                    "FROM invoice_history WHERE vendor_id = ? "
                    "AND upper(trim(invoice_number)) = upper(trim(?))",
                    (row["vendor_id"], invoice_number))]
            matches.append(match)
    return {"found": bool(matches), "matches": matches}


def get_purchase_order(po_number: str) -> dict:
    with db.connect_ro() as conn:
        po = conn.execute("SELECT * FROM purchase_orders WHERE upper(po_number) = upper(?)",
                          (po_number.strip(),)).fetchone()
        if po is None:
            return {"found": False, "po_number": po_number}
        received = {r["sku"]: r["qty"] for r in conn.execute(
            "SELECT sku, SUM(qty_received) AS qty FROM goods_receipts WHERE po_number = ? GROUP BY sku",
            (po["po_number"],))}
        lines = [
            {**dict(r), "qty_received": received.get(r["sku"], 0)}
            for r in conn.execute(
                "SELECT line_no, sku, description, qty_ordered, unit_price FROM po_lines "
                "WHERE po_number = ? ORDER BY line_no", (po["po_number"],))
        ]
    return {"found": True, **dict(po), "lines": lines}


def _fn(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": properties, "required": required,
                       "additionalProperties": False}}}


_STR = {"type": "string"}
_NUM = {"type": "number"}
TOOL_SCHEMAS: list[dict] = [
    _fn("read_invoice", "Read an invoice PDF and return its text.",
        {"path": {**_STR, "description": "Path such as data/invoices/case-001.pdf"}}, ["path"]),
    _fn("lookup_vendor",
        "Find a vendor in the vendor master by tax ID (preferred) or by name. "
        "Returns status (active/blocked) and the vendor's open purchase orders. "
        "Pass the invoice number to also get duplicate_invoices: invoices this vendor "
        "already has on record with the same number (empty list = not a duplicate).",
        {"tax_id": _STR, "name": _STR, "invoice_number": _STR}, []),
    _fn("get_purchase_order",
        "Get a purchase order: vendor, status (open/closed), and each line with SKU, "
        "ordered quantity, unit price and quantity received so far.",
        {"po_number": _STR}, ["po_number"]),
    _fn("submit_decision",
        "Submit the final decision. Call exactly once, as the last step. Report the invoice's "
        "lines, subtotal, tax and total exactly as printed; the harness checks the arithmetic.",
        {
            # Printed figures come first so the model writes them down before deciding.
            "lines": {"type": "array", "description": "Every invoice line, exactly as printed.",
                      "items": {"type": "object",
                                "properties": {"sku": _STR, "qty": _NUM, "unit_price": _NUM,
                                               "amount": _NUM},
                                "required": ["sku", "qty", "unit_price", "amount"]}},
            "subtotal": {**_NUM, "description": "As printed."},
            "tax": {**_NUM, "description": "As printed."},
            "invoice_total": {**_NUM, "description": "As printed."},
            "decision": {"type": "string", "enum": list(DECISIONS)},
            "reason_codes": {"type": "array", "items": {"type": "string", "enum": list(REASON_CODES)},
                             "description": "Empty for APPROVE."},
            "vendor_id": {"type": ["string", "null"]},
            "po_number": {"type": ["string", "null"]},
            "invoice_number": _STR,
            "explanation": {**_STR, "description": "One or two sentences for the AP clerk."},
        },
        ["lines", "subtotal", "tax", "invoice_total", "decision", "reason_codes",
         "invoice_number", "explanation"]),
]

TOOLS: dict[str, Callable[..., dict]] = {
    "read_invoice": read_invoice,
    "lookup_vendor": lookup_vendor,
    "get_purchase_order": get_purchase_order,
}
_SCHEMA_BY_NAME = {s["function"]["name"]: s["function"]["parameters"] for s in TOOL_SCHEMAS}


_JSON_TYPES = {"string": str, "number": (int, float), "integer": int, "array": list,
               "object": dict, "boolean": bool, "null": type(None)}


def _type_name(v: object) -> str:
    return next((t for t, py in _JSON_TYPES.items() if isinstance(v, py) and not
                 (t in ("number", "integer") and isinstance(v, bool))), type(v).__name__)


def schema_problems(value: object, schema: dict, where: str = "") -> list[str]:
    """Check a value against the JSON-Schema subset the tool schemas use
    (type, enum, properties, required, additionalProperties, items)."""
    label = where or "arguments"
    types = schema.get("type")
    if types:
        allowed = [types] if isinstance(types, str) else types
        if not any(isinstance(value, _JSON_TYPES[t]) and not (t in ("number", "integer") and isinstance(value, bool))
                   for t in allowed):
            return [f"{label} must be {' or '.join(allowed)}, got {_type_name(value)}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{label} must be one of {list(schema['enum'])}, got {value!r}"]
    problems: list[str] = []
    if isinstance(value, dict) and "properties" in schema:
        props = schema["properties"]
        problems += [f"{where + '.' if where else ''}{k} is missing" for k in schema.get("required", [])
                     if k not in value]
        if schema.get("additionalProperties") is False:
            problems += [f"{where + '.' if where else ''}{k} is not a known argument (known: {', '.join(props)})"
                         for k in value if k not in props]
        for k, v in value.items():
            if k in props:
                problems += schema_problems(v, props[k], f"{where + '.' if where else ''}{k}")
    if isinstance(value, list) and "items" in schema:
        for i, v in enumerate(value):
            problems += schema_problems(v, schema["items"], f"{label}[{i}]")
    return problems


def parse_args(name: str, raw: str | None) -> dict[str, Any]:
    """Parse and validate a tool call's arguments against its schema, before anything runs.
    (Some endpoints, SubAPI included, do not validate what the model sends.)"""
    if name not in _SCHEMA_BY_NAME:
        raise ToolError(f"unknown tool '{name}'; available: {', '.join(_SCHEMA_BY_NAME)}")
    try:
        args = json.loads(raw or "{}")
    except json.JSONDecodeError as e:
        raise ToolError(f"invalid arguments for {name}: not valid JSON ({e}). "
                        f"Send one JSON object and call {name} again.") from e
    problems = schema_problems(args, _SCHEMA_BY_NAME[name])
    if problems:
        raise ToolError(f"invalid arguments for {name}: " + "; ".join(problems[:6])
                        + f". Fix them and call {name} again.")
    return args


# A system fault is not the model's doing: it gets told not to guess, and may HOLD with SYSTEM_ERROR.
_FAULT_ADVICE = ("This is a system fault, not your arguments. Do not guess what it would have returned: "
                 "if the check cannot be done another way, call submit_decision with HOLD and reason code "
                 "SYSTEM_ERROR, saying which check could not be done.")
SYSTEM_FAULT_MARK = "This is a system fault"
_POOL = ThreadPoolExecutor(max_workers=8, thread_name_prefix="tool")


def _transient(e: BaseException) -> bool:
    if isinstance(e, (TimeoutError, ConnectionError)):
        return True
    return isinstance(e, sqlite3.OperationalError) and any(w in str(e) for w in ("locked", "busy"))


def output_problem(name: str, result: object) -> str | None:
    """Check a tool's result has the shape the model relies on. A broken or empty response must not
    look like a real answer: an empty vendor lookup would otherwise read as 'unknown vendor'."""
    if not isinstance(result, dict):
        return f"returned {type(result).__name__}, not an object"
    if name == "read_invoice":
        if not isinstance(result.get("text"), str):
            return "no text field"
        if not result["text"].strip():
            return "the invoice has no readable text (empty or scanned PDF)"
    elif name == "lookup_vendor":
        if not isinstance(result.get("found"), bool) or not isinstance(result.get("matches"), list):
            return "missing or malformed found/matches"
        if result["found"] != bool(result["matches"]):
            return "found disagrees with matches"
        if any(not isinstance(m, dict) or not m.get("vendor_id") or m.get("status") not in ("active", "blocked")
               for m in result["matches"]):
            return "a vendor match has no vendor_id or status"
    elif name == "get_purchase_order":
        if not isinstance(result.get("found"), bool):
            return "missing or malformed found"
        if result["found"] and (not isinstance(result.get("lines"), list)
                                or result.get("status") not in ("open", "closed")):
            return "purchase order without lines or status"
    return None


def call_tool(name: str, raw_args: str | None, *, timeout_s: float = 10.0, retries: int = 2,
              fault_set: faults.Faults = (),
              on_retry: Callable[[int, str, float], None] | None = None) -> tuple[dict, str | None]:
    """Run a tool: validate arguments, run with a timeout, retry transient failures with backoff,
    check the result's shape. Returns (result, error); errors come back as data for the model."""
    try:
        args = parse_args(name, raw_args)
    except ToolError as e:
        return {"error": str(e)}, str(e)
    fn = faults.wrap(name, TOOLS[name], fault_set, timeout_s)
    for attempt in range(retries + 1):
        try:
            result = _POOL.submit(fn, **args).result(timeout=timeout_s)
        except ToolError as e:
            return {"error": str(e)}, str(e)
        except Exception as e:  # keep the run alive; the trace records what broke
            why = f"timed out after {timeout_s:g} s" if isinstance(e, TimeoutError) else f"{type(e).__name__}: {e}"
            if _transient(e) and attempt < retries:
                wait = backoff_s(attempt, 0.2, 2.0)
                if on_retry:
                    on_retry(attempt + 1, why, wait)
                time.sleep(wait)
                continue
            tried = f"; tried {attempt + 1} times" if attempt else ""
            msg = (f"{name} is unavailable ({why}{tried}). " if _transient(e)
                   else f"{name} failed with an internal error ({why}). ") + _FAULT_ADVICE
            return {"error": msg}, msg
        problem = output_problem(name, result)
        if problem:
            msg = f"{name} returned unusable data ({problem}). " + _FAULT_ADVICE
            return {"error": msg}, msg
        return result, None
    raise AssertionError("unreachable")


def is_system_fault(error: str | None) -> bool:
    return bool(error) and SYSTEM_FAULT_MARK in error


def _money(x: float) -> str:
    return f"{x:,.2f}"


def arithmetic_problems(args: dict) -> list[str]:
    """Recompute the invoice's own arithmetic from the figures the agent reported."""
    problems = []
    for line in args["lines"]:
        expected = round(line["qty"] * line["unit_price"], 2)
        if abs(line["amount"] - expected) > MONEY_EPS:
            problems.append(f"{line['sku']}: {line['qty']} x {_money(line['unit_price'])} = "
                            f"{_money(expected)}, but the line says {_money(line['amount'])}")
    line_sum = round(sum(l["amount"] for l in args["lines"]), 2)
    if abs(args["subtotal"] - line_sum) > MONEY_EPS:
        problems.append(f"line amounts sum to {_money(line_sum)}, "
                        f"but the subtotal says {_money(args['subtotal'])}")
    expected_total = round(args["subtotal"] + args["tax"], 2)
    if abs(args["invoice_total"] - expected_total) > MONEY_EPS:
        problems.append(f"subtotal + tax = {_money(expected_total)}, "
                        f"but the total says {_money(args['invoice_total'])}")
    return problems


def unprinted_figures(args: dict, invoice_text: str) -> list[str]:
    """Reported money figures that don't appear in the invoice text (misread or invented)."""
    figures = [("subtotal", args["subtotal"]), ("tax", args["tax"]),
               ("total", args["invoice_total"])]
    for line in args["lines"]:
        figures += [(f"{line['sku']} unit price", line["unit_price"]),
                    (f"{line['sku']} amount", line["amount"])]
    return [f"{name} {_money(value)}" for name, value in figures
            if _money(value) not in invoice_text]


def _check_figures(args: dict, invoice_path: str | None) -> str | None:
    lines = args.get("lines")
    if not isinstance(lines, list) or not lines or not all(
            isinstance(l, dict) and all(isinstance(l.get(k), (int, float))
                                        for k in ("qty", "unit_price", "amount"))
            and isinstance(l.get("sku"), str) for l in lines):
        return "lines must list every invoice line with sku, qty, unit_price and amount"
    if not all(isinstance(args.get(k), (int, float)) for k in ("subtotal", "tax", "invoice_total")):
        return "subtotal, tax and invoice_total must be numbers"
    if invoice_path:
        missing = unprinted_figures(args, read_invoice(invoice_path)["text"])
        if missing:
            return ("these figures are not on the invoice: " + "; ".join(missing)
                    + ". Report every figure exactly as printed.")
    if args["decision"] == "REJECT":
        return None  # policy stops before the arithmetic check
    problems = arithmetic_problems(args)
    codes = args["reason_codes"]
    if problems and "MATH_ERROR" not in codes:
        return ("the invoice's own arithmetic is wrong: " + "; ".join(problems)
                + ". Under the policy that is MATH_ERROR (HOLD).")
    if not problems and "MATH_ERROR" in codes:
        return "the printed figures add up correctly, so MATH_ERROR does not apply."
    return None


def validate_decision(raw_args: str | None, invoice_path: str | None = None,
                      tool_faults: int = 0) -> tuple[dict | None, str | None]:
    """Check a submit_decision call. With invoice_path, also check the reported figures
    against the invoice text and recompute the arithmetic in code. tool_faults = how many tool
    calls in this run ended in a system fault (SYSTEM_ERROR is accepted only after one)."""
    try:
        args = parse_args("submit_decision", raw_args)
    except ToolError as e:
        return None, str(e)
    decision, codes = args.get("decision"), args.get("reason_codes")
    if decision not in DECISIONS:
        return None, f"decision must be one of {DECISIONS}"
    if not isinstance(codes, list) or any(c not in REASON_CODES for c in codes):
        return None, f"reason_codes must be a list drawn from {REASON_CODES}"
    if decision == "APPROVE" and codes:
        return None, "APPROVE must have no reason codes"
    if decision != "APPROVE" and not codes:
        return None, f"{decision} needs at least one reason code"
    if decision == "REJECT" and not any(c in REJECT_CODES for c in codes):
        return None, f"REJECT needs one of {REJECT_CODES}"
    if "SYSTEM_ERROR" in codes:
        if decision != "HOLD":
            return None, "SYSTEM_ERROR goes with HOLD"
        if not tool_faults:
            return None, ("SYSTEM_ERROR is only for when a tool failed in this run, and none has. "
                          "Finish the checks and decide on the evidence")
        return args, None  # the checks could not all be done; a person takes over
    if "UNKNOWN_VENDOR" not in codes and not args.get("vendor_id"):
        return None, "vendor_id is required: give the vendor_id you matched (null only for UNKNOWN_VENDOR)"
    if decision != "REJECT" and "PO_NOT_FOUND" not in codes and not args.get("po_number"):
        return None, ("po_number is required: give the PO you matched the invoice to "
                      "(null only for REJECT or PO_NOT_FOUND)")
    try:
        figures_error = _check_figures(args, invoice_path)
    except ToolError as e:
        return None, str(e)
    if figures_error:
        return None, figures_error
    return args, None
