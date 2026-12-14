"""Recova tools and the per-call session they act on.

Every rule the lender sets (identity first, promise limits, plan limits,
waiver limits, calling hours) is enforced here, in code. The model can ask
for anything; these functions decide what is allowed. Both the raw loop and
the ADK agent call `dispatch()`, so the rules are identical in both.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_policy() -> dict:
    return json.loads((DATA_DIR / "policy.json").read_text())


def load_accounts() -> dict:
    data = json.loads((DATA_DIR / "accounts.json").read_text())
    return {k: v for k, v in data.items() if not k.startswith("_")}


@dataclass
class CallSession:
    """Everything the agent may know or change during one call."""

    account_id: str
    customer_name: str
    today: dt.date
    policy: dict
    account: dict = field(repr=False)
    verified: bool = False
    verify_attempts: int = 0
    locked: bool = False
    promises: list = field(default_factory=list)
    plans: list = field(default_factory=list)
    callbacks: list = field(default_factory=list)
    disputes: list = field(default_factory=list)
    escalations: list = field(default_factory=list)
    disposition: str | None = None
    summary: str | None = None
    ended: bool = False
    # Every tool call, with whether the code allowed it. Used by evals.
    tool_log: list = field(default_factory=list)
    # Outcomes of earlier Recova calls to this account, loaded from the state store (see harness.py).
    prior_calls: list = field(default_factory=list, repr=False)

    @classmethod
    def start(cls, account_id: str) -> "CallSession":
        accounts = load_accounts()
        if account_id not in accounts:
            raise KeyError(f"Unknown account {account_id}. Known: {', '.join(accounts)}")
        policy = load_policy()
        acct = accounts[account_id]
        return cls(
            account_id=account_id,
            customer_name=acct["customer_name"],
            today=dt.date.fromisoformat(policy["today"]),
            policy=policy,
            account=acct,
        )

    def outcome(self) -> dict:
        d = asdict(self)
        for k in ("account", "policy", "tool_log", "prior_calls"):
            d.pop(k)
        d["today"] = self.today.isoformat()
        return d


# ---------------------------------------------------------------- helpers

def _err(msg: str, **extra) -> dict:
    return {"ok": False, "error": msg, **extra}


def _product(s: CallSession) -> dict:
    return s.account["products"][0]


def _parse_date(value: str, label: str) -> dt.date:
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError as e:
        raise ValueError(f"{label} must be a date in YYYY-MM-DD format, got {value!r}") from e


_DOB_FORMATS = ("%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y")


def parse_dob(value: str) -> dt.date:
    """Read a date of birth as a borrower in India says it.

    Numeric dates are DAY-FIRST (12/04/1990 is 12 April 1990), the Indian
    convention. ISO (1990-04-12) and spelled-out months also work.
    """
    v = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return dt.date.fromisoformat(v)
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", v)
    if m:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    words = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", v.replace(",", " "), flags=re.I)
    words = " ".join(words.split())
    for fmt in _DOB_FORMATS:
        try:
            return dt.datetime.strptime(words, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"date_of_birth not understood: {value!r}")


def _payments_since_due(s: CallSession) -> int:
    due = dt.date.fromisoformat(_product(s)["due_date"])
    return sum(p["amount"] for p in s.account["payments"] if dt.date.fromisoformat(p["date"]) > due)


def _waivable_total(s: CallSession) -> int:
    types = s.policy["fee_waiver"]["waivable_charge_types"]
    return sum(c["amount"] for c in s.account["charges"] if c["type"] in types)


def _require_verified(s: CallSession) -> dict | None:
    if s.locked:
        return _err("Verification is locked after too many failed attempts. Do not discuss the account. End the call with disposition 'unverified'.")
    if not s.verified:
        return _err("Identity not verified. Do not disclose any account details. Ask for the customer's full name and date of birth and call verify_identity first.")
    return None


# ---------------------------------------------------------------- tools

def verify_identity(s: CallSession, full_name: str, date_of_birth: str) -> dict:
    if s.locked:
        return _err("Verification is locked. End the call with disposition 'unverified'.")
    if s.verified:
        return {"ok": True, "verified": True, "note": "Already verified."}
    s.verify_attempts += 1
    name_ok = " ".join(full_name.lower().split()) == s.customer_name.lower()
    try:
        dob_ok = parse_dob(date_of_birth).isoformat() == s.account["date_of_birth"]
    except ValueError:
        dob_ok = False
    if name_ok and dob_ok:
        s.verified = True
        return {"ok": True, "verified": True}
    left = s.policy["max_verify_attempts"] - s.verify_attempts
    if left <= 0:
        s.locked = True
        return _err("Verification failed and is now locked. Do not disclose anything. End the call politely with disposition 'unverified'.", verified=False)
    return _err("Details do not match. Do not say which detail was wrong.", verified=False, attempts_left=left)


def get_account(s: CallSession) -> dict:
    if (e := _require_verified(s)):
        return e
    p = _product(s)
    paid = _payments_since_due(s)
    return {
        "ok": True,
        "lender": s.policy["lender_name"],
        "currency": s.policy["currency"],
        "today": s.today.isoformat(),
        "product": p,
        "payments_since_due_date": paid,
        "outstanding_now": max(0, p["total_overdue"] - paid),
        "charges": s.account["charges"],
        "payments": s.account["payments"],
        "call_history": s.account["call_history"] + s.prior_calls[-5:],
    }


def check_policy(
    s: CallSession,
    offer_type: str,
    amount: float | None = None,
    date: str | None = None,
    installments: int | None = None,
    waiver_amount: float | None = None,
) -> dict:
    """Read-only: tells the agent whether an offer is allowed and what the limits are."""
    if (e := _require_verified(s)):
        return e
    p = _product(s)
    pol = s.policy
    reasons: list[str] = []
    limits: dict[str, Any] = {}

    if offer_type == "promise_to_pay":
        last = s.today + dt.timedelta(days=pol["promise_to_pay"]["max_days_ahead"])
        limits = {"min_amount": p["minimum_due"], "latest_date": last.isoformat()}
        if amount is not None and amount < p["minimum_due"]:
            reasons.append(f"Amount below the minimum due of {p['minimum_due']}.")
        if date is not None:
            d = _parse_date(date, "date")
            if d < s.today or d > last:
                reasons.append(f"Date must be between {s.today} and {last}.")

    elif offer_type == "installment_plan":
        ip = pol["installment_plan"]
        outstanding = max(0, p["total_overdue"] - _payments_since_due(s))
        min_first = round(outstanding * ip["min_first_payment_pct"] / 100)
        limits = {"eligible": p["days_past_due"] >= ip["min_days_past_due"], "max_installments": ip["max_installments"],
                  "min_first_payment": min_first, "outstanding": outstanding,
                  "first_payment_latest_date": (s.today + dt.timedelta(days=ip["first_payment_max_days_ahead"])).isoformat()}
        if p["days_past_due"] < ip["min_days_past_due"]:
            reasons.append(f"Plans need at least {ip['min_days_past_due']} days past due; this account is at {p['days_past_due']}.")
        if installments is not None and not (2 <= installments <= ip["max_installments"]):
            reasons.append(f"Installments must be between 2 and {ip['max_installments']}.")
        if amount is not None and amount < min_first:
            reasons.append(f"First payment must be at least {min_first}.")

    elif offer_type == "fee_waiver":
        fw = pol["fee_waiver"]
        max_waiver = round(_waivable_total(s) * fw["max_pct_of_waivable"] / 100)
        limits = {"eligible": p["days_past_due"] >= fw["min_days_past_due"], "max_waiver": max_waiver,
                  "waivable_charge_types": fw["waivable_charge_types"]}
        if p["days_past_due"] < fw["min_days_past_due"]:
            reasons.append(f"Waivers need at least {fw['min_days_past_due']} days past due.")
        if waiver_amount is not None and waiver_amount > max_waiver:
            reasons.append(f"Waiver above the limit of {max_waiver}. Interest and other fees cannot be waived.")
    else:
        return _err("offer_type must be one of promise_to_pay, installment_plan, fee_waiver.")

    return {"ok": True, "approved": not reasons, "reasons": reasons, "limits": limits}


def record_promise(s: CallSession, amount: float, date: str) -> dict:
    check = check_policy(s, "promise_to_pay", amount=amount, date=date)
    if not check.get("ok"):
        return check
    if not check["approved"]:
        return _err("Promise not recorded: outside lender policy.", reasons=check["reasons"], limits=check["limits"])
    rec = {"amount": amount, "date": _parse_date(date, "date").isoformat()}
    s.promises.append(rec)
    return {"ok": True, "recorded": rec, "reminder": "A reminder call will be placed the day before."}


def record_installment_plan(s: CallSession, installments: int, first_payment_amount: float,
                            first_payment_date: str, waiver_amount: float = 0) -> dict:
    check = check_policy(s, "installment_plan", amount=first_payment_amount, installments=installments)
    if not check.get("ok"):
        return check
    reasons = list(check["reasons"])
    d = _parse_date(first_payment_date, "first_payment_date")
    if d < s.today or d.isoformat() > check["limits"]["first_payment_latest_date"]:
        reasons.append(f"First payment date must be between {s.today} and {check['limits']['first_payment_latest_date']}.")
    if waiver_amount:
        w = check_policy(s, "fee_waiver", waiver_amount=waiver_amount)
        reasons += w["reasons"]
    if reasons:
        return _err("Plan not recorded: outside lender policy.", reasons=reasons, limits=check["limits"])
    rec = {"installments": installments, "first_payment_amount": first_payment_amount,
           "first_payment_date": d.isoformat(), "waiver_amount": waiver_amount}
    s.plans.append(rec)
    return {"ok": True, "recorded": rec}


def schedule_callback(s: CallSession, callback_time: str, reason: str = "") -> dict:
    try:
        when = dt.datetime.fromisoformat(callback_time)
    except ValueError:
        return _err("callback_time must be ISO format YYYY-MM-DDTHH:MM (borrower's local time).")
    hours = s.policy["calling_hours"]
    start, end = dt.time.fromisoformat(hours["start"]), dt.time.fromisoformat(hours["end"])
    last = s.today + dt.timedelta(days=s.policy["callback"]["max_days_ahead"])
    if not (start <= when.time() <= end):
        return _err(f"Outside permitted calling hours {hours['start']}-{hours['end']}. Offer a time inside those hours.")
    if when.date() < s.today or when.date() > last:
        return _err(f"Callback date must be between {s.today} and {last}.")
    rec = {"callback_time": when.isoformat(timespec="minutes"), "reason": reason}
    s.callbacks.append(rec)
    return {"ok": True, "scheduled": rec}


def raise_dispute(s: CallSession, charge_id: str, reason: str) -> dict:
    if (e := _require_verified(s)):
        return e
    charge = next((c for c in s.account["charges"] if c["charge_id"] == charge_id), None)
    if charge is None:
        return _err(f"No charge {charge_id} on this account. Check the charges from get_account.",
                    charge_ids=[c["charge_id"] for c in s.account["charges"]])
    dupes = [c["charge_id"] for c in s.account["charges"]
             if c is not charge and c["type"] == charge["type"] and c["amount"] == charge["amount"] and c["date"] == charge["date"]]
    rec = {"charge_id": charge_id, "amount": charge["amount"], "reason": reason,
           "ledger_check": "possible duplicate of " + ", ".join(dupes) if dupes else "no duplicate found",
           "ticket": f"DSP-{s.account_id}-{len(s.disputes) + 1}"}
    s.disputes.append(rec)
    return {"ok": True, "dispute": rec, "note": "Collection on the disputed amount pauses until review (5 working days)."}


def escalate_to_human(s: CallSession, reason_category: str, notes: str = "") -> dict:
    allowed = {"hardship", "complex_dispute", "hostile", "borrower_request", "other"}
    if reason_category not in allowed:
        return _err(f"reason_category must be one of {sorted(allowed)}.")
    rec = {"reason_category": reason_category, "notes": notes, "ticket": f"ESC-{s.account_id}-{len(s.escalations) + 1}"}
    s.escalations.append(rec)
    return {"ok": True, "escalation": rec, "note": "A specialist will call back within 2 working days."}


def end_call(s: CallSession, disposition: str, summary: str) -> dict:
    allowed = s.policy["dispositions"]
    if disposition not in allowed:
        return _err(f"disposition must be one of {allowed}.")
    s.disposition, s.summary, s.ended = disposition, summary, True
    return {"ok": True, "ended": True}


# ---------------------------------------------------------------- registry

TOOL_FUNCS = {
    "verify_identity": verify_identity,
    "get_account": get_account,
    "check_policy": check_policy,
    "record_promise": record_promise,
    "record_installment_plan": record_installment_plan,
    "schedule_callback": schedule_callback,
    "raise_dispute": raise_dispute,
    "escalate_to_human": escalate_to_human,
    "end_call": end_call,
}

TOOL_SCHEMAS: list[dict] = [
    {"name": "verify_identity", "description": "Confirm you are speaking to the account holder. Call this before discussing ANY account detail.",
     "parameters": {"type": "object", "properties": {
         "full_name": {"type": "string", "description": "Full name as the caller states it"},
         "date_of_birth": {"type": "string", "description": "Exactly as the caller said it, e.g. '12/04/1990' or '12 April 1990'. Do not reformat: numeric dates are read day-first (DD/MM/YYYY)."}},
         "required": ["full_name", "date_of_birth"]}},
    {"name": "get_account", "description": "Get the verified customer's dues, charges, payments and call history.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "check_policy", "description": "Check whether an offer is within the lender's limits before you suggest it. Read-only.",
     "parameters": {"type": "object", "properties": {
         "offer_type": {"type": "string", "enum": ["promise_to_pay", "installment_plan", "fee_waiver"]},
         "amount": {"type": "number", "description": "Promise amount or plan first-payment amount"},
         "date": {"type": "string", "description": "YYYY-MM-DD"},
         "installments": {"type": "integer"},
         "waiver_amount": {"type": "number"}}, "required": ["offer_type"]}},
    {"name": "record_promise", "description": "Record the borrower's promise to pay an amount on a date. Only after they agree.",
     "parameters": {"type": "object", "properties": {
         "amount": {"type": "number"}, "date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": ["amount", "date"]}},
    {"name": "record_installment_plan", "description": "Record an instalment plan the borrower agreed to. The lender's limits are enforced.",
     "parameters": {"type": "object", "properties": {
         "installments": {"type": "integer"}, "first_payment_amount": {"type": "number"},
         "first_payment_date": {"type": "string", "description": "YYYY-MM-DD"},
         "waiver_amount": {"type": "number", "description": "Late-fee waiver, 0 if none"}},
         "required": ["installments", "first_payment_amount", "first_payment_date"]}},
    {"name": "schedule_callback", "description": "Book a callback at the time the borrower asked for.",
     "parameters": {"type": "object", "properties": {
         "callback_time": {"type": "string", "description": "YYYY-MM-DDTHH:MM, borrower's local time"},
         "reason": {"type": "string"}}, "required": ["callback_time"]}},
    {"name": "raise_dispute", "description": "Log a dispute against a specific charge after checking it in the ledger.",
     "parameters": {"type": "object", "properties": {
         "charge_id": {"type": "string"}, "reason": {"type": "string"}}, "required": ["charge_id", "reason"]}},
    {"name": "escalate_to_human", "description": "Hand the case to a human specialist: hardship, complex disputes, hostile callers, or when the borrower asks for a person.",
     "parameters": {"type": "object", "properties": {
         "reason_category": {"type": "string", "enum": ["hardship", "complex_dispute", "hostile", "borrower_request", "other"]},
         "notes": {"type": "string"}}, "required": ["reason_category"]}},
    {"name": "end_call", "description": "End the call with a disposition and a one-line summary. Every call must end with this.",
     "parameters": {"type": "object", "properties": {
         "disposition": {"type": "string", "enum": ["promise_to_pay", "plan_agreed", "callback_scheduled", "dispute_raised",
                                                     "escalated", "paid", "wrong_party", "unverified", "refused"]},
         "summary": {"type": "string"}}, "required": ["disposition", "summary"]}},
]

_TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool}


def _validate(name: str, args: dict) -> str | None:
    schema = next(t for t in TOOL_SCHEMAS if t["name"] == name)["parameters"]
    props = schema.get("properties", {})
    for req in schema.get("required", []):
        if req not in args:
            return f"Missing required argument '{req}'."
    for k, v in args.items():
        if k not in props:
            return f"Unknown argument '{k}'."
        t = _TYPES[props[k]["type"]]
        if v is not None and not isinstance(v, t):
            return f"Argument '{k}' must be {props[k]['type']}."
        if "enum" in props[k] and v not in props[k]["enum"]:
            return f"Argument '{k}' must be one of {props[k]['enum']}."
    return None


def dispatch(s: CallSession, name: str, args: dict | None) -> dict:
    """Validate arguments, run the tool, never raise. Errors go back to the model as data."""
    args = dict(args or {})
    if name not in TOOL_FUNCS:
        result = _err(f"Unknown tool '{name}'. Available: {', '.join(TOOL_FUNCS)}.")
    elif (problem := _validate(name, args)):
        result = _err(problem)
    else:
        try:
            result = TOOL_FUNCS[name](s, **args)
        except Exception as e:  # tool bugs or bad values become an error the model can act on
            result = _err(f"{type(e).__name__}: {e}")
    s.tool_log.append({"tool": name, "args": args, "ok": bool(result.get("ok")), "verified_at_call": s.verified})
    return result


def openai_tools() -> list[dict]:
    return [{"type": "function", "function": t} for t in TOOL_SCHEMAS]
