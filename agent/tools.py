"""Agent tools. Every argument is validated here (SubAPI does not validate tool-call arguments).
Writes happen only in apply_change, and only after the human confirmer says yes."""
from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from datetime import datetime
from typing import Callable

from . import ledger
from .config import Settings
from .ledger import Decision
from .repo_text import TEMPLATE, apply_arb_change, check_arb_change, find_text

Confirmer = Callable[[dict], bool]

# Frameworks may run several tool calls from one model response concurrently. The read-modify-write of the
# log (next id) and the .arb files, and the human prompt, must be one at a time.
_WRITE_LOCK = threading.Lock()


def always_yes(_: dict) -> bool:
    return True


def always_no(_: dict) -> bool:
    return False


def cli_confirmer(p: dict) -> bool:
    print("\n--- Proposed change ---")
    print(f"  where:    {p['key'] or p['location']}")
    print(f"  old:      {p['old']!r}\n  new:      {p['new_text']!r}")
    print(f"  why:      {p['reason']}\n  asked by: {p['requested_by']}")
    print(f"  client confirmation: {p['confirmed_by'] or 'PENDING (not named in notes)'}")
    if p.get("warning"):
        print(f"  WARNING:  {p['warning']}")
    return input("Apply this change? [y/N] ").strip().lower() in ("y", "yes")


def _fn(name, desc, props, required):
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": {
        "type": "object", "properties": props, "required": required}}}


S = {"type": "string"}
TOOL_SCHEMAS = [
    _fn("find_text", "Find UI text in the Flutter app by exact l10n key or by visible wording. Returns matches "
        "with key (null for hard-coded strings), file, line, text, kind.", {"query": S}, ["query"]),
    _fn("key_history", "Decision history for a text key: current value, past decisions, and whether a proposed "
        "new text would revert an earlier decision (flip-flop).", {"key": S, "proposed": S}, ["key"]),
    _fn("search_log", "Search the decision log by words (key, text, reason, people). Optional ISO dates.",
        {"query": S, "since": S, "until": S}, ["query"]),
    _fn("propose_change", "Draft one text change from the call notes. Use key for l10n text, or key=null plus "
        "location 'file:line' for hard-coded text. confirmed_by ONLY if the notes say that person confirmed/approved; "
        "otherwise omit it. source_quote must be copied from the notes.",
        {"key": {"type": ["string", "null"]}, "location": S, "new_text": S, "reason": S, "requested_by": S,
         "source_quote": S, "confirmed_by": {"type": ["string", "null"]}},
        ["key", "new_text", "reason", "requested_by", "source_quote"]),
    _fn("apply_change", "Ask the developer to confirm a proposal; if they agree, edit the app and record the "
        "decision. If they decline, the decision is recorded as rejected.", {"proposal_id": S}, ["proposal_id"]),
]
_SCHEMA = {t["function"]["name"]: t["function"]["parameters"] for t in TOOL_SCHEMAS}
READ_TOOLS = ("find_text", "key_history", "search_log")
LOOP_LIMIT = 2  # identical tool calls allowed per run before the loop guard answers instead
_APPROVAL = re.compile(r"\b(confirm(?:ed|s)?|approv(?:ed|es|al)|sign(?:ed|s)?[- ]?off|signed off|ok(?:'d|ayed)|agreed)\b", re.I)
_GENERIC = {"client", "dev", "developer", "team", "the", "we", "us", "someone", "everyone", "pm", "po"}


class _ToolTimeout(Exception):
    pass


def _norm_ws(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')).strip().casefold()


def _validate(name: str, args: dict) -> str | None:
    params = _SCHEMA[name]
    missing = [r for r in params["required"] if r not in args]
    if missing:
        return f"missing required argument(s) {missing}"
    for k, v in args.items():
        if k not in params["properties"]:
            return f"unknown argument '{k}'"
        allowed = params["properties"][k]["type"]
        allowed = allowed if isinstance(allowed, list) else [allowed]
        if not ((v is None and "null" in allowed) or (isinstance(v, str) and "string" in allowed)):
            return f"argument '{k}' must be {' or '.join(allowed)}"
    return None


class Toolbox:
    def __init__(self, settings: Settings, notes_text: str = "", call_id: str = "", call_date: str = "",
                 confirmer: Confirmer = always_no, applied_by: str = "developer", read_only: bool = False):
        self.s = settings
        self.notes = notes_text
        self.call_id = call_id
        self.call_date = call_date or datetime.now().date().isoformat()
        self.confirmer = confirmer
        self.applied_by = applied_by
        self.proposals: dict[str, dict] = {}
        self.decisions_written: list[str] = []
        self.read_only = read_only
        self.allowed = READ_TOOLS if read_only else tuple(_SCHEMA)
        self._seen_calls: dict[str, int] = {}  # Week 2 loop guard

    @property
    def schemas(self) -> list[dict]:
        return [t for t in TOOL_SCHEMAS if t["function"]["name"] in self.allowed]

    def dispatch(self, name: str, args_json: str) -> str:
        if name not in self.allowed:
            return f"ERROR: unknown tool '{name}'. Available: {sorted(self.allowed)}"
        try:
            args = json.loads(args_json or "{}")
            if not isinstance(args, dict):
                raise ValueError
        except ValueError:
            return "ERROR: arguments must be a JSON object"
        err = _validate(name, args)
        if err:
            return f"ERROR: {err}. Fix the arguments and call {name} again."
        sig = f"{name}:{json.dumps(args, sort_keys=True)}"
        self._seen_calls[sig] = self._seen_calls.get(sig, 0) + 1
        if self._seen_calls[sig] > LOOP_LIMIT:  # loop guard: the same call can't give a new answer
            return (f"ERROR: repeated call — {name} was already called {LOOP_LIMIT} times with these exact "
                    "arguments; the result will not change. Use the earlier result, try different arguments, "
                    "or finish and list the item under Unresolved.")
        try:
            result = self._call_tool(name, args)
        except _ToolTimeout:
            return f"ERROR: {name} timed out after {self.s.tool_timeout_s:g}s; try again once or move on"
        except Exception as e:  # tool failure goes back to the model as an actionable message
            return f"ERROR: {name} failed: {e}"
        if not isinstance(result, dict):  # a tool must answer with an object the model can read
            return f"ERROR: {name} returned {type(result).__name__}, expected an object. Treat it as no result."
        if not result:
            return f"ERROR: {name} returned an empty result. Treat it as no result; don't guess."
        if result.get("count") == 0 and "hint" not in result:
            result = {**result, "hint": ("No match. Try once more with a shorter query: one distinctive word from "
                                        "the notes (e.g. 'streak'). If that also finds nothing, don't guess a key: "
                                        "list this item under Unresolved.")}
        return json.dumps(result, ensure_ascii=False)

    def _call_tool(self, name: str, args: dict):
        fn = getattr(self, name)
        if name == "apply_change" or not self.s.tool_timeout_s:
            return fn(**args)  # the gate waits for a human: never time it out
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            return pool.submit(fn, **args).result(timeout=self.s.tool_timeout_s)
        except FuturesTimeout:
            raise _ToolTimeout() from None
        finally:
            pool.shutdown(wait=False)  # don't block the run on a stuck read tool

    # --- read tools ---
    def find_text(self, query: str) -> dict:
        hits = find_text(self.s.app_dir, query)
        return {"matches": hits, "count": len(hits)}

    def key_history(self, key: str, proposed: str | None = None) -> dict:
        return ledger.key_history(self.s.log_path, key, proposed)

    def search_log(self, query: str, since: str | None = None, until: str | None = None) -> dict:
        found = ledger.search(self.s.log_path, query, since, until)
        return {"decisions": [d.__dict__ for d in found], "count": len(found)}

    # --- write path ---
    def _approver_in_notes(self, person: str | None) -> bool:
        """True only if a line of the notes names this person (whole word) AND states an approval.
        Attendee lists, labels and look-alike words don't count. Limitation: it does not tie the approval
        to a specific change (Week 2)."""
        if not person or not person.strip():
            return False
        first = person.split("(")[0].strip().split()[0].casefold()
        if first in _GENERIC or len(first) < 2:
            return False
        name = re.compile(rf"\b{re.escape(first)}\b", re.I)
        return any(name.search(line) and _APPROVAL.search(line) for line in self.notes.splitlines())

    def propose_change(self, key, new_text, reason, requested_by, source_quote, confirmed_by=None, location=None):
        if self.notes and _norm_ws(source_quote).strip('"\' .') not in _norm_ws(self.notes):
            return {"error": "source_quote must be copied word-for-word from the call notes; copy the exact sentence"}
        if key is None:
            if not location:
                return {"error": "hard-coded text needs location 'file:line' (from find_text)"}
            old = None
            hist = {"current": None, "reverts": None}
        else:
            hits = [h for h in find_text(self.s.app_dir, key) if h["key"] == key]
            if not hits:
                return {"error": f"key '{key}' not found in {TEMPLATE}; use find_text to locate the right key"}
            old = hits[0]["text"]
            if old == new_text:
                return {"error": f"'{key}' already reads {new_text!r}; nothing to change"}
            hist = ledger.key_history(self.s.log_path, key, new_text)
        if confirmed_by and not self._approver_in_notes(confirmed_by):
            confirmed_by = None  # never record an approval the notes don't contain
        pid = f"P-{len(self.proposals) + 1}"
        warning = None
        if hist["reverts"]:
            warning = (f"Flip-flop: this reverts decision {hist['reverts']} — {key} was changed away from "
                       f"{new_text!r} before. Confirm the client really wants to go back.")
        p = {"proposal_id": pid, "key": key, "location": location, "old": old, "new_text": new_text,
             "reason": reason, "requested_by": requested_by, "source_quote": source_quote,
             "confirmed_by": confirmed_by, "status": "confirmed" if confirmed_by else "pending",
             "reverts": hist["reverts"], "warning": warning}
        self.proposals[pid] = p
        return p

    def apply_change(self, proposal_id: str) -> dict:
        with _WRITE_LOCK:
            return self._apply_change(proposal_id)

    def _apply_change(self, proposal_id: str) -> dict:
        p = self.proposals.get(proposal_id)
        if not p:
            return {"error": f"unknown proposal_id '{proposal_id}'. Known: {sorted(self.proposals)}"}
        if p.get("decision_id"):
            return {"error": f"{proposal_id} was already handled as {p['decision_id']}"}
        if p["key"] is not None:
            check_arb_change(self.s.app_dir, p["key"], p["new_text"])  # fail BEFORE asking or allocating an id
        did = ledger.next_id(self.s.log_path)
        prev = ledger.key_history(self.s.log_path, p["key"])["entries"] if p["key"] else []
        d = Decision(id=did, date=self.call_date, call_id=self.call_id, key=p["key"],
                     file=str(TEMPLATE) if p["key"] else p["location"], old=p["old"], new=p["new_text"],
                     reason=p["reason"], requested_by=p["requested_by"], confirmed_by=p["confirmed_by"],
                     status=p["status"], source_quote=p["source_quote"],
                     supersedes=prev[-1]["id"] if prev else None, reverts=p["reverts"])
        if p["key"] is None:
            ledger.append(self.s.log_path, d)
            p["decision_id"] = did
            self.decisions_written.append(did)
            return {"applied": False, "decision_id": did,
                    "message": "Hard-coded text is not edited automatically: move it to l10n first. Request recorded."}
        try:
            ok = bool(self.confirmer(p))
            note = "Developer declined; recorded as rejected."
        except Exception as e:  # e.g. no terminal for the y/N prompt: treat as a "no", and say why
            ok, note = False, f"Could not ask the developer ({type(e).__name__}); recorded as rejected."
        if not ok:
            d.status = "rejected"
            ledger.append(self.s.log_path, d)
            p["decision_id"] = did
            self.decisions_written.append(did)
            return {"applied": False, "decision_id": did, "message": note}
        d.stale_locales = apply_arb_change(self.s.app_dir, p["key"], p["new_text"], did)
        d.applied, d.applied_by = True, self.applied_by
        d.applied_at = datetime.now().isoformat(timespec="seconds")
        ledger.append(self.s.log_path, d)
        p["decision_id"] = did
        self.decisions_written.append(did)
        return {"applied": True, "decision_id": did, "status": d.status, "stale_locales": d.stale_locales}
