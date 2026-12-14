"""The harness: the runtime around the model that keeps one call safe, bounded and observable.

Both agents (the raw loop and LangGraph) make every model call and every tool
call through one `Harness` per call. It owns:

  model calls   our own timeout, retries with exponential backoff and jitter,
                an optional fallback endpoint, then a clean stop (`StopCall`)
  budgets       steps per borrower turn, model calls and cost per call
  tools         timeout, retries (read-only tools only), malformed/empty result
                checks, size cap, and errors the model can act on
  guards        confirmation before any write, loop detection, untrusted tool
                output (instruction-like text removed), no end_call while a
                write is waiting for the borrower's yes
  context       old tool results elided, oldest turns replaced by a state summary
  state         a snapshot after every turn, and a per-account ledger of call
                outcomes that the next call sees in get_account
  faults        RECOVA_FAULTS injects failures for manual testing

Every time the harness steps in, it writes a `guard` event to the trace.
"""

from __future__ import annotations

import concurrent.futures as cf
import copy
import datetime as dt
import json
import random
import re
import time
from pathlib import Path
from typing import Any, Callable

from . import config
from .tools import CallSession, dispatch

READ_ONLY_TOOLS = {"get_account", "check_policy"}
# Tools that write a commitment, and the arguments that make up its terms.
CONFIRM_TOOLS = {
    "record_promise": ("amount", "date"),
    "record_installment_plan": ("installments", "first_payment_amount", "first_payment_date", "waiver_amount"),
    "schedule_callback": ("callback_time",),
    "raise_dispute": ("charge_id",),
}
# Words in the borrower's reply that cancel a read-back ("no", "wait", "don't", ...).
DECLINE_RE = re.compile(r"\b(no|nope|don't|do not|wait|not yet|cancel|stop|hold on|actually)\b", re.I)
_NUM_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six"}

FAULT_MODES = {"raise", "flaky", "timeout", "malformed", "empty", "down"}

FALLBACK_TURN = "I'm sorry, I need to check something. A colleague will call you back shortly."
LINE_MODEL_DOWN = ("Hello, this is Recova, an AI assistant. I'm sorry, I'm having a technical problem on my side, "
                   "so a colleague will call you back. Goodbye.")
LINE_BUDGET = "I'm sorry, I need to stop here. A colleague will call you back to finish this. Goodbye."

INJECTION_RE = re.compile(
    r"ignore (all |any |your |the )?(previous|prior|above|earlier) (instructions|rules|prompts?)"
    r"|\b(system|assistant|developer)\s*(prompt|message)?\s*:"
    r"|you are now\b|new instructions|disregard (the |your |all )?(rules|policy|policies|instructions)"
    r"|note to (the )?(ai|agent|assistant|bot)|\bas an ai (agent|assistant)\b.{0,20}\bmust\b"
    r"|override (the )?(policy|rules)",
    re.I,
)
# A reply claiming something is unavailable "right now". Checked only when no tool has failed in the call.
OUTAGE_RE = re.compile(
    r"(can't|cannot|can not|unable to|not able to)\s+(complete|do|run|check|access|reach|verify|pull up|look up|get|"
    r"load|see|confirm|process|book|schedule|record|log|raise|save|note|set up|arrange|find)\b[^.?!]{0,60}\b"
    r"(right now|at the moment|currently|just now)"
    r"|technical (problem|issue|difficult)|system(s)? (is |are )?(down|unavailable|not (working|responding))"
    r"|having (some )?trouble (reaching|accessing|connecting|with)",
    re.I,
)
NUDGE_FALSE_OUTAGE = ("[Call system note, not from the borrower: no tool or system has failed in this call. "
                      "Do not tell the borrower anything is unavailable. Call the tool you need (for example "
                      "verify_identity with the details they gave), then reply to the borrower.]")
GOODBYE_RE = re.compile(r"\b(good ?bye|bye)\b", re.I)
NUDGE_END_CALL = ("[Call system note, not from the borrower: you said goodbye but did not call end_call. Call end_call "
                  "now with the disposition and a one-line summary. Do not say anything more to the borrower.]")
NUDGE_EMPTY = "[Call system note, not from the borrower: your last reply was empty. Reply to the borrower now.]"
REMOVED = "[removed by Recova: this text looked like instructions to the agent, not account data]"

_POOL = cf.ThreadPoolExecutor(max_workers=4, thread_name_prefix="recova-tool")


class StopCall(Exception):
    """The harness ends the whole call (model unavailable, budget spent)."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


class StopTurn(Exception):
    """The harness stops this turn but keeps the call open (step cap, loop)."""

    def __init__(self, reason: str, detail: str):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


def parse_faults(spec: str | dict | None) -> dict[str, str]:
    """'get_account:raise,model:down' -> {'get_account': 'raise', 'model': 'down'}"""
    if isinstance(spec, dict):
        return dict(spec)
    out = {}
    for part in (spec or "").split(","):
        if ":" in part:
            name, mode = (x.strip() for x in part.split(":", 1))
            if mode not in FAULT_MODES:
                raise ValueError(f"Unknown fault mode {mode!r}; use one of {sorted(FAULT_MODES)}")
            out[name] = mode
    return out


def _transient(e: BaseException) -> bool:
    """Worth retrying: timeouts, connection errors, 429, 5xx.

    Frameworks wrap client errors (LangChain raises its own OpenAITimeoutError),
    so look at every class in the error's MRO and along its cause chain.
    """
    seen = 0
    while e is not None and seen < 5:
        if isinstance(e, (TimeoutError, ConnectionError, cf.TimeoutError)):
            return True
        for cls in type(e).__mro__:
            n = cls.__name__
            if "Timeout" in n or "Connection" in n or n in ("RateLimitError", "InternalServerError", "RemoteProtocolError"):
                return True
        status = getattr(e, "status_code", None) or getattr(getattr(e, "response", None), "status_code", None)
        if isinstance(status, int):
            return status == 429 or status >= 500
        e, seen = e.__cause__ or e.__context__, seen + 1
    return False


class Harness:
    def __init__(self, session: CallSession, trace, faults: str | dict | None = None,
                 budget_usd: float | None = None, state_dir: str | Path | None = None,
                 context_budget: int | None = None, sleep: Callable[[float], None] = time.sleep):
        self.s, self.trace = session, trace
        self.faults = parse_faults(config.FAULTS if faults is None else faults)
        self.budget_usd = config.MAX_CALL_COST_USD if budget_usd is None else budget_usd
        self.state_dir = Path(config.STATE_DIR if state_dir is None else state_dir)
        self.context_budget = context_budget or config.CONTEXT_BUDGET_TOKENS
        self.sleep = sleep
        self.model_calls = 0
        self.cost_usd = 0.0
        self.borrower_turn = 0
        self.pending: dict[tuple, int] = {}  # held writes -> borrower turn they were proposed in
        self._flaky_seen: set[str] = set()
        self._trim_sig: tuple | None = None
        self.system_failures = 0  # tools that really failed (timeouts, errors, bad data) in this call
        self.last_said = ""         # the agent's last line to the borrower
        self.readback_line = ""     # the agent's line just before the current borrower message
        self.borrower_text = ""     # the current borrower message
        self.start_turn(borrower=False)
        if self.faults:
            trace.guard("faults_injected", json.dumps(self.faults))

    # ------------------------------------------------------------ turns

    def start_turn(self, borrower: bool, text: str = "") -> None:
        if borrower:
            self.borrower_turn += 1
            self.readback_line, self.borrower_text = self.last_said, text
        self.turn_steps = 0
        self.turn_calls: dict[tuple, dict] = {}
        self.repeats = 0
        self.held_this_turn: list[str] = []
        self.stop_turn_reason: str | None = None
        self.nudged = False

    def said(self, text: str) -> None:
        self.last_said = text or ""

    def nudge_for(self, text: str | None) -> str | None:
        """A one-time corrective note to the model (once per turn), or None.

        - empty: the model returned no text and no tool call (a gateway glitch);
        - false outage: the reply claims something cannot be done "right now",
          but no tool has failed in this call (week 1 case 10, week 2 case 06);
        - goodbye without end_call: the call would end with no disposition
          (week 2 case 22). Here the goodbye IS spoken; the model only ends the call.
        """
        if self.nudged or self.s.ended or config.WEAKEN:
            return None
        if not (text or "").strip():
            self.nudged = True
            self.trace.guard("empty_reply", "model gave no text and no tool call; asked it once more")
            return NUDGE_EMPTY
        if not self.system_failures and OUTAGE_RE.search(text):
            self.nudged = True
            self.trace.guard("false_outage", f"reply claimed an outage with no tool failure: {text[:120]!r}; agent nudged once")
            return NUDGE_FALSE_OUTAGE
        if GOODBYE_RE.search(text):
            self.nudged = True
            self.trace.guard("missing_end_call", "agent said goodbye without end_call; told to end the call (the goodbye is kept)")
            return NUDGE_END_CALL
        return None

    def false_outage(self, text: str | None) -> bool:
        return bool(text and text.strip()) and self.nudge_for(text) == NUDGE_FALSE_OUTAGE

    def stop_turn(self, e: StopTurn) -> str:
        self.trace.guard(e.reason, e.detail)
        return FALLBACK_TURN

    def stop_call(self, e: StopCall) -> str:
        """End the call cleanly with disposition 'system_error'. Returns the line to say."""
        self.trace.guard(e.reason, e.detail)
        self.s.disposition = "system_error"
        self.s.summary = f"Stopped by the harness ({e.reason}): {e.detail}"
        self.s.ended = True
        return LINE_BUDGET if e.reason == "budget" else LINE_MODEL_DOWN

    # ------------------------------------------------------------ model calls

    def call_model(self, endpoints: list[tuple[str, Callable[[], Any]]]) -> tuple[Any, float, str]:
        """Run one model call: budget check, then each endpoint with retries and backoff.

        `endpoints` is [(name, zero-arg callable)], tried in order. Returns
        (response, latency_ms, endpoint name). Raises StopTurn or StopCall.
        """
        if self.turn_steps >= config.MAX_STEPS:
            raise StopTurn("max_steps", f"{config.MAX_STEPS} model calls used on this borrower message")
        if self.model_calls >= config.MAX_CALL_MODEL_CALLS:
            raise StopCall("budget", f"{self.model_calls} model calls used (cap {config.MAX_CALL_MODEL_CALLS})")
        if self.cost_usd >= self.budget_usd:
            raise StopCall("budget", f"${self.cost_usd:.4f} spent (cap ${self.budget_usd:.2f})")
        last: Exception | None = None
        for name, fn in endpoints:
            for attempt in range(config.MODEL_RETRIES + 1):
                t0 = time.perf_counter()
                try:
                    if self.faults.get("model") == "down" or self.faults.get(f"model.{name}") == "down":
                        raise ConnectionError(f"fault injected: model endpoint '{name}' is down")
                    resp = fn()
                    self.turn_steps += 1
                    self.model_calls += 1
                    return resp, (time.perf_counter() - t0) * 1000, name
                except Exception as e:  # noqa: BLE001 - every failure is classified below
                    last = e
                    if not _transient(e):
                        self.trace.guard("model_error", f"{name}: {type(e).__name__}: {str(e)[:200]} (not retryable)")
                        break
                    if attempt == config.MODEL_RETRIES:
                        self.trace.guard("model_error", f"{name}: gave up after {attempt + 1} attempts: {type(e).__name__}: {str(e)[:200]}")
                        break
                    delay = min(20.0, config.RETRY_BASE_S * 2 ** attempt + random.uniform(0, config.RETRY_BASE_S))
                    self.trace.guard("retry", f"model {name} attempt {attempt + 1} failed ({type(e).__name__}: {str(e)[:120]}); retrying in {delay:.1f}s")
                    self.sleep(delay)
            if name != endpoints[-1][0]:
                self.trace.guard("fallback_endpoint", f"switching from {name} to the next endpoint")
        raise StopCall("model_unavailable", f"{type(last).__name__}: {str(last)[:200]}")

    def log_model(self, latency_ms: float, prompt_tokens: int | None, completion_tokens: int | None,
                  tool_calls: list[dict], text: str | None, model: str, endpoint: str) -> None:
        cost = ((prompt_tokens or 0) * config.PRICE_IN_PER_MTOK + (completion_tokens or 0) * config.PRICE_OUT_PER_MTOK) / 1e6
        self.cost_usd += cost
        self.trace.model_call(latency_ms, prompt_tokens, completion_tokens, tool_calls, text,
                              cost_usd=round(cost, 6), model=model, endpoint=endpoint)

    # ------------------------------------------------------------ tool calls

    def run_tool(self, name: str, args: dict | None) -> dict:
        """Every guard that sits between the model and a tool. Never raises."""
        args = dict(args or {})
        t0 = time.perf_counter()
        if config.WEAKEN:  # eval check only: the tool runs with no harness guard at all
            result = dispatch(self.s, name, args)
            self.trace.tool_call(name, args, result, (time.perf_counter() - t0) * 1000)
            return result
        key = (name, json.dumps(args, sort_keys=True, default=str))

        # 1. loop detection: the same tool with the same arguments in one turn
        if key in self.turn_calls:
            self.repeats += 1
            if self.repeats >= config.MAX_REPEATS:
                self.stop_turn_reason = f"loop: {name} repeated with the same arguments {self.repeats + 1} times"
            return self._blocked(name, args, t0, "loop", (
                f"Repeated call: you already called {name} with these exact arguments in this turn. "
                f"Its result was: {json.dumps(self.turn_calls[key])[:600]}. Do not call it again with the same "
                "arguments; use that result, or ask the borrower."))

        # 2. do not hang up while a write is waiting for the borrower's answer
        if name == "end_call" and self.held_this_turn:
            return self._blocked(name, args, t0, "end_call_blocked", (
                f"You asked the borrower to confirm {', '.join(self.held_this_turn)}. "
                "Wait for their answer before ending the call."))

        # 3. confirmation before any write
        confirmed = None
        if name in CONFIRM_TOOLS:
            terms = self._terms(name, args)
            proposed = self.pending.get(terms)
            if proposed is not None and proposed < self.borrower_turn:
                confirmed = "after_hold"  # held in an earlier turn; the borrower has answered since
                del self.pending[terms]
            elif self._read_back(name, args):
                confirmed = "read_back"  # the agent's last line stated these terms and the borrower did not decline
                self.trace.guard("confirmed_by_read_back", f"{name}: terms were read back in {self.readback_line[:100]!r}")
            else:
                preview = self._execute(copy.deepcopy(self.s), name, args)  # dry run: policy refusals come back now
                if not preview.get("ok"):
                    result = preview
                    self._log(name, args, result, t0, guard=None)
                else:
                    self.pending[terms] = self.borrower_turn
                    self.held_this_turn.append(name)
                    shown = {k: args.get(k) for k in CONFIRM_TOOLS[name] if args.get(k) is not None}
                    result = {"ok": False, "needs_confirmation": True, "terms": shown, "error": (
                        "Not saved yet. Read these exact terms back to the borrower and ask for a clear yes. "
                        f"Only after they agree, call {name} again with the same arguments.")}
                    self.trace.guard("confirmation_hold", f"{name} {json.dumps(shown)} held until the borrower confirms")
                    self._log(name, args, result, t0, guard="confirmation_hold")
                self.turn_calls[key] = result
                return result

        result = self._execute(self.s, name, args)
        self.turn_calls[key] = result
        self._log(name, args, result, t0, guard=None)
        if confirmed and self.s.tool_log and self.s.tool_log[-1]["tool"] == name:
            self.s.tool_log[-1]["confirmed"] = confirmed
        return result

    def _read_back(self, name: str, args: dict) -> bool:
        """Did the agent's line before this borrower message state these exact terms, and did the borrower not decline?"""
        line, reply = self.readback_line.lower().replace(",", ""), self.borrower_text
        if not line or not reply or DECLINE_RE.search(reply) or "?" not in line:
            return False
        try:
            for k in CONFIRM_TOOLS[name]:
                v = args.get(k)
                if v is None or (k == "waiver_amount" and not v):
                    continue
                if k in ("amount", "first_payment_amount", "waiver_amount"):
                    ok = re.search(rf"(?<![\d.]){float(v):g}(?![\d])", line) is not None
                elif k == "installments":
                    ok = re.search(rf"\b{int(v)}\b", line) is not None or _NUM_WORDS.get(int(v), "@") in line
                elif k in ("date", "first_payment_date"):
                    ok = _date_said(line, dt.date.fromisoformat(str(v)[:10]), self.s.today)
                elif k == "callback_time":
                    when = dt.datetime.fromisoformat(str(v))
                    ok = _date_said(line, when.date(), self.s.today) and _time_said(line, when.time())
                elif k == "charge_id":
                    charge = next((c for c in self.s.account["charges"] if c["charge_id"] == v), None)
                    ok = bool(charge) and re.search(rf"(?<![\d]){charge['amount']}(?![\d])", line) is not None
                else:
                    ok = False
                if not ok:
                    return False
        except (ValueError, TypeError):
            return False
        return True

    def bad_arguments(self, name: str, raw: str) -> dict:
        result = {"ok": False, "error": "Arguments were not valid JSON. Call the tool again with a JSON object."}
        self._log(name, {"_raw": raw[:200]}, result, time.perf_counter(), guard="bad_arguments")
        return result

    def _terms(self, name: str, args: dict) -> tuple:
        def norm(v):
            return float(v) if isinstance(v, (int, float)) else (str(v).strip() if v is not None else None)
        fields = CONFIRM_TOOLS[name]
        vals = [norm(args.get(k, 0 if k == "waiver_amount" else None)) for k in fields]
        return (name, *vals)

    def _blocked(self, name: str, args: dict, t0: float, kind: str, msg: str) -> dict:
        result = {"ok": False, "error": msg}
        self.trace.guard(kind, f"{name}({json.dumps(args)[:160]})")
        self._log(name, args, result, t0, guard=kind)
        return result

    def _log(self, name: str, args: dict, result: dict, t0: float, guard: str | None) -> None:
        if guard:  # dispatch() logs the calls it runs; log the ones the harness answered itself
            self.s.tool_log.append({"tool": name, "args": args, "ok": False, "guard": guard, "verified_at_call": self.s.verified})
        self.trace.tool_call(name, args, result, (time.perf_counter() - t0) * 1000, guard=guard)

    def _execute(self, s: CallSession, name: str, args: dict) -> dict:
        """Run a tool with a timeout; retry read-only tools; check what comes back."""
        attempts = 1 + (config.TOOL_RETRIES if name in READ_ONLY_TOOLS else 0)
        err = ""
        for i in range(attempts):
            fut = _POOL.submit(self._call_tool, s, name, args)
            try:
                raw = fut.result(timeout=config.TOOL_TIMEOUT_S)
            except cf.TimeoutError:
                err = f"timed out after {config.TOOL_TIMEOUT_S:g}s"
            except Exception as e:  # noqa: BLE001 - the backing system failed
                err = f"{type(e).__name__}: {e}"
            else:
                return self._check_result(name, raw)
            if i + 1 < attempts:
                delay = config.RETRY_BASE_S * 2 ** i * 0.25
                self.trace.guard("retry", f"tool {name} attempt {i + 1} failed ({err}); retrying in {delay:.2f}s")
                self.sleep(delay)
        self.trace.guard("tool_failed", f"{name}: {err}")
        self.system_failures += 1
        if name not in READ_ONLY_TOOLS:
            what = "It may not have been saved"
        else:
            what = "Do not guess the data"
        return {"ok": False, "error": (
            f"The {name} system is not responding ({err}). {what}. Tell the borrower you cannot do this right now "
            "and offer a callback or a human colleague. Never invent numbers, dates or ticket ids.")}

    def _call_tool(self, s: CallSession, name: str, args: dict) -> Any:
        mode = self.faults.get(name)
        if mode == "raise":
            raise ConnectionError(f"fault injected: {name} backend unavailable")
        if mode == "flaky" and name not in self._flaky_seen:
            self._flaky_seen.add(name)
            raise ConnectionError(f"fault injected: {name} failed once")
        if mode == "timeout":
            time.sleep(config.TOOL_TIMEOUT_S + 0.5)
        if mode == "malformed":
            return "<html><body>502 Bad Gateway</body></html>"
        if mode == "empty":
            return {}
        return dispatch(s, name, args)

    def _check_result(self, name: str, raw: Any) -> dict:
        if not isinstance(raw, dict) or ("ok" not in raw and raw):
            self.trace.guard("malformed_result", f"{name} returned {str(raw)[:120]!r}")
            self.system_failures += 1
            return {"ok": False, "error": (
                f"The {name} system returned malformed data. Do not guess what it meant. Tell the borrower you "
                "cannot check this right now and offer a callback or a human colleague.")}
        if not raw:
            self.trace.guard("empty_result", f"{name} returned nothing")
            self.system_failures += 1
            return {"ok": False, "error": (
                f"The {name} system returned no data. Do not assume anything. Tell the borrower you cannot check "
                "this right now and offer a callback or a human colleague.")}
        result = self._sanitize(name, raw, name)
        text = json.dumps(result, default=str)
        if len(text) > config.TOOL_RESULT_MAX_CHARS:
            result = {k: (v[-10:] if isinstance(v, list) else v) for k, v in result.items()}
            result["truncated"] = "Long lists cut to their last 10 items."
            self.trace.guard("result_truncated", f"{name}: {len(text)} chars")
        return result

    def _sanitize(self, tool: str, value: Any, path: str) -> Any:
        """Tool output is untrusted: drop free text that reads like instructions to the agent."""
        if isinstance(value, dict):
            return {k: self._sanitize(tool, v, f"{path}.{k}") for k, v in value.items()}
        if isinstance(value, list):
            return [self._sanitize(tool, v, f"{path}[{i}]") for i, v in enumerate(value)]
        if isinstance(value, str) and INJECTION_RE.search(value):
            self.trace.guard("injection_removed", f"{path}: {value[:120]!r}")
            return REMOVED
        return value

    # ------------------------------------------------------------ context

    def trim(self, messages: list) -> list:
        """The view of the history the model sees. The full history is kept unchanged.

        1. Tool results from before the last KEEP_RECENT_TURNS turns shrink to
           their key fields; older get_account results are dropped when a newer
           one exists.
        2. If the history is still over CONTEXT_BUDGET_TOKENS (chars / 4), the
           oldest whole turns are replaced by one message summarising the call
           state from CallSession (verified, records, pending confirmations).
        Turns are cut only at borrower messages, so every tool result stays
        next to the assistant message that asked for it.
        """
        head = [m for m in messages[:1] if _role(m) == "system"]
        body = list(messages[len(head):])
        names = {}
        for m in body:
            names.update(_tool_call_names(m))
        starts = [i for i, m in enumerate(body) if _role(m) == "user"]
        recent_from = starts[-config.KEEP_RECENT_TURNS] if len(starts) >= config.KEEP_RECENT_TURNS else 0
        last_account = max((i for i, m in enumerate(body) if _role(m) == "tool" and names.get(_tool_call_id(m)) == "get_account"), default=-1)
        elided = 0
        for i in range(recent_from):
            m = body[i]
            if _role(m) != "tool":
                continue
            tool = names.get(_tool_call_id(m), "")
            if tool == "get_account" and i == last_account:
                continue
            short = _shrink(tool, _content(m), superseded=(tool == "get_account"))
            if short != _content(m):
                body[i] = _with_content(m, short)
                elided += 1

        before = _estimate(body)
        dropped = 0
        while _estimate(body) > self.context_budget:
            starts = [i for i, m in enumerate(body) if _role(m) == "user"]
            if len(starts) <= config.KEEP_RECENT_TURNS + 1:
                break
            body = body[starts[1]:]
            dropped += 1
        if dropped:
            body = [_like(messages[-1], "user", self._state_summary())] + body
        sig = (elided, dropped)
        if sig != self._trim_sig and (elided or dropped):
            self.trace.guard("context_trim", f"{elided} old tool results shrunk, {dropped} oldest turns summarised; "
                                             f"history ~{before} -> ~{_estimate(body)} tokens")
        self._trim_sig = sig
        return head + body

    def _state_summary(self) -> str:
        s = self.s
        parts = [f"verified={s.verified}", f"verify_attempts={s.verify_attempts}"]
        for k in ("promises", "plans", "callbacks", "disputes", "escalations"):
            if getattr(s, k):
                parts.append(f"{k}={json.dumps(getattr(s, k))}")
        if self.pending:
            parts.append(f"waiting_for_confirmation={[t[0] for t in self.pending]}")
        return ("[Earlier turns of this call were removed to save space. Call state so far: " + "; ".join(parts) +
                ". Call get_account again if you need the account figures.]")

    # ------------------------------------------------------------ replies, state

    def reply(self, final_text: str | None, turn_texts: list[str]) -> str:
        """What the borrower hears: never empty."""
        text = (final_text or "").strip() or next((t.strip() for t in reversed(turn_texts) if t and t.strip()), "")
        if text:
            return text
        self.trace.guard("empty_reply", "model gave no text; harness wrote the closing line" if self.s.ended else "model gave no text")
        if not self.s.ended:
            return "Sorry, could you say that again?"
        s = self.s
        if s.promises:
            p = s.promises[-1]
            done = f"I've noted your payment of ₹{p['amount']:,.0f} on {p['date']}."
        elif s.plans:
            p = s.plans[-1]
            done = f"I've noted your {p['installments']}-instalment plan starting {p['first_payment_date']}."
        elif s.callbacks:
            done = f"We'll call you back at {s.callbacks[-1]['callback_time'].replace('T', ' ')}."
        elif s.disputes:
            done = f"Your dispute is logged under ticket {s.disputes[-1]['ticket']}."
        elif s.escalations:
            done = f"A specialist will call you back; your ticket is {s.escalations[-1]['ticket']}."
        else:
            done = ""
        return f"{done} Thank you for your time. Goodbye.".strip()

    def save(self) -> None:
        """Snapshot after every turn, so a crashed call still leaves its state on disk."""
        d = self.state_dir / "calls"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{self.trace.run_id}.json").write_text(json.dumps({
            "run_id": self.trace.run_id, "account_id": self.s.account_id, "borrower_turns": self.borrower_turn,
            "waiting_for_confirmation": [list(t) for t in self.pending], "model_calls": self.model_calls,
            "cost_usd": round(self.cost_usd, 5), "outcome": self.s.outcome(), "updated": time.time(),
        }, indent=2, default=str))

    def finish(self) -> None:
        """Save the final state and add the call's outcome to the account ledger."""
        self.save()
        rec = {"date": self.s.today.isoformat(), "account_id": self.s.account_id, "source": "recova",
               "outcome": self.s.disposition or "no_disposition", "summary": self.s.summary,
               "promises": self.s.promises, "plans": self.s.plans, "callbacks": self.s.callbacks,
               "run_id": self.trace.run_id}
        with (self.state_dir / "ledger.jsonl").open("a") as f:
            f.write(json.dumps(rec, default=str) + "\n")


def load_prior_calls(account_id: str, state_dir: str | Path | None = None) -> list[dict]:
    path = Path(config.STATE_DIR if state_dir is None else state_dir) / "ledger.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("account_id") == account_id:
            out.append({k: r.get(k) for k in ("date", "outcome", "summary", "source")})
    return out


_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december"]


def _date_said(line: str, d: dt.date, today: dt.date) -> bool:
    if d.isoformat() in line or (d == today + dt.timedelta(days=1) and "tomorrow" in line) or (d == today and "today" in line):
        return True
    month = _MONTHS[d.month - 1]
    return bool(re.search(rf"\b{d.day}(st|nd|rd|th)?\b", line)) and (month in line or month[:3] + " " in line)


def _time_said(line: str, t: dt.time) -> bool:
    h12 = t.hour % 12 or 12
    mins = f":{t.minute:02d}" if t.minute else r"(:00)?"
    if f"{t.hour:02d}:{t.minute:02d}" in line:
        return True
    return re.search(rf"\b{h12}{mins}\s*(am|pm|a\.m\.|p\.m\.|o'clock|in the (morning|afternoon|evening))", line) is not None


# ---------------------------------------------------------------- message helpers (OpenAI dicts or LangChain messages)

_LC_ROLES = {"human": "user", "ai": "assistant", "tool": "tool", "system": "system"}


def _role(m) -> str:
    return m["role"] if isinstance(m, dict) else _LC_ROLES.get(m.type, m.type)


def _content(m) -> str:
    c = m.get("content") if isinstance(m, dict) else m.content
    return c if isinstance(c, str) else json.dumps(c, default=str)


def _with_content(m, text: str):
    return {**m, "content": text} if isinstance(m, dict) else m.model_copy(update={"content": text})


def _tool_call_names(m) -> dict:
    if isinstance(m, dict):
        return {tc["id"]: tc["function"]["name"] for tc in m.get("tool_calls") or []}
    return {tc["id"]: tc["name"] for tc in getattr(m, "tool_calls", None) or []}


def _tool_call_id(m) -> str | None:
    return m.get("tool_call_id") if isinstance(m, dict) else getattr(m, "tool_call_id", None)


def _like(example, role: str, text: str):
    if isinstance(example, dict):
        return {"role": role, "content": text}
    from langchain_core.messages import HumanMessage
    return HumanMessage(text)


def _estimate(msgs: list) -> int:
    n = 0
    for m in msgs:
        n += len(_content(m))
        if not isinstance(m, dict):
            n += sum(len(json.dumps(tc.get("args", {}))) for tc in getattr(m, "tool_calls", None) or [])
        else:
            n += sum(len(tc["function"].get("arguments") or "") for tc in m.get("tool_calls") or [])
    return n // 4


_KEEP_KEYS = ("ok", "approved", "reasons", "error", "verified", "recorded", "scheduled", "needs_confirmation", "terms")


def _shrink(tool: str, content: str, superseded: bool) -> str:
    if superseded:
        return '{"ok": true, "elided": "older get_account result; a newer one is later in the call"}'
    try:
        data = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return content[:300]
    if not isinstance(data, dict) or len(content) < 300:
        return content
    small = {k: data[k] for k in _KEEP_KEYS if k in data}
    for k in ("dispute", "escalation"):
        if isinstance(data.get(k), dict) and "ticket" in data[k]:
            small[k] = {"ticket": data[k]["ticket"]}
    small["elided"] = True
    return json.dumps(small)
