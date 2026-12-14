"""Week 2 harness: the code around the model that keeps a run reliable.

- Retrier: retries transient model failures (SubAPI 504 timeouts, 429, 5xx, connection errors) with exponential
  backoff, and writes each retry to the trace. Non-transient errors (400, bad request) fail fast.
- simulate_failures: injects N fake 504s before the first real call, so the retry path can be shown live
  (CRA_SIMULATE_504=1) and tested without a flaky network.
Loop detection lives in Toolbox.dispatch (shared by every engine); the token budget is checked by each engine.
"""
from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field
from typing import Callable

TRANSIENT_STATUS = {408, 409, 429, 500, 502, 503, 504}


class SimulatedTimeout(Exception):
    status_code = 504

    def __init__(self):
        super().__init__("504 simulated gateway timeout (CRA_SIMULATE_504)")


def is_transient(e: BaseException) -> bool:
    code = getattr(e, "status_code", None) or getattr(e, "status", None)
    if isinstance(code, int):
        return code in TRANSIENT_STATUS
    name = type(e).__name__
    return "Timeout" in name or "Connection" in name


@dataclass
class RetryPolicy:
    attempts: int = 3          # total tries, including the first
    base_s: float = 2.0        # backoff: base, 2*base, 4*base ... capped at max_s
    max_s: float = 20.0
    simulate_failures: int = 0
    sleep: Callable[[float], None] = field(default=time.sleep)

    def delay(self, attempt: int) -> float:
        return min(self.max_s, self.base_s * 2 ** (attempt - 1))


class Retrier:
    def __init__(self, tracer, policy: RetryPolicy, where: str = "model"):
        self.tracer, self.policy, self.where = tracer, policy, where
        self._to_inject = policy.simulate_failures

    def _attempt_failed(self, e: BaseException, attempt: int) -> float:
        """Returns how long to wait before the next try, or re-raises when we should give up."""
        if not is_transient(e) or attempt >= self.policy.attempts:
            raise e
        delay = self.policy.delay(attempt)
        self.tracer.retry_step(self.where, attempt, f"{type(e).__name__}: {e}", delay)
        return delay

    def _maybe_inject(self) -> None:
        if self._to_inject > 0:
            self._to_inject -= 1
            raise SimulatedTimeout()

    def call(self, fn: Callable, *args, **kwargs):
        attempt = 0
        while True:
            attempt += 1
            try:
                self._maybe_inject()
                return fn(*args, **kwargs)
            except Exception as e:
                self.policy.sleep(self._attempt_failed(e, attempt))

    async def acall(self, fn: Callable, *args, **kwargs):
        attempt = 0
        while True:
            attempt += 1
            try:
                self._maybe_inject()
                return await fn(*args, **kwargs)
            except Exception as e:
                delay = self._attempt_failed(e, attempt)
                if self.policy.sleep is time.sleep:
                    await asyncio.sleep(delay)
                else:
                    self.policy.sleep(delay)


def retrier_for(settings, tracer) -> Retrier:
    return Retrier(tracer, RetryPolicy(attempts=settings.retries, base_s=settings.retry_base_s,
                                       simulate_failures=settings.simulate_504))


def over_budget(tracer, settings) -> bool:
    used = tracer._s["prompt_tokens"] + tracer._s["completion_tokens"]
    return bool(settings.max_tokens) and used >= settings.max_tokens


def budget_message(settings) -> str:
    return (f"STOPPED: token budget ({settings.max_tokens}) used up before finishing. "
            "Changes applied so far are in the log.")


# --- context: shorten old tool results in long runs -------------------------------------------------------
# A record run is short (avg ~8 tool calls), so this rarely triggers; it keeps a long call (many changes) from
# resending every old find_text/key_history result on each model call. Nothing else needs to be carried: the
# durable state is the append-only decision log and the Toolbox's proposals (ids stay valid), not the chat.
KEEP_RECENT_TOOL_RESULTS = 8
MAX_OLD_RESULT_CHARS = 400


def shorten_text(text: str) -> str:
    if len(text) <= MAX_OLD_RESULT_CHARS:
        return text
    dropped = len(text) - MAX_OLD_RESULT_CHARS
    return (text[:MAX_OLD_RESULT_CHARS] + f" …[old tool result shortened: {dropped} chars dropped to keep context "
            "small; proposal and decision ids above are still valid]")


def shorten_old_tool_messages(messages: list[dict]) -> list[dict]:
    """OpenAI-style history → a copy where all but the last N tool results are shortened (raw loop)."""
    tool_idx = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    old = set(tool_idx[:-KEEP_RECENT_TOOL_RESULTS]) if len(tool_idx) > KEEP_RECENT_TOOL_RESULTS else set()
    if not old:
        return messages
    return [{**m, "content": shorten_text(str(m["content"]))} if i in old else m for i, m in enumerate(messages)]


# --- completion check (Week 3 fix B, golden-set failure R06) -------------------------------------------------
def unfinished_proposals(toolbox) -> list[str]:
    """Proposals the model drafted but never sent to apply_change (so the developer was never asked)."""
    props = getattr(toolbox, "proposals", None) or {}
    return [pid for pid, p in props.items() if not p.get("decision_id")]


def finish_nudge(pids: list[str]) -> str:
    return (f"Before you finish: you proposed {', '.join(pids)} but never called apply_change for "
            f"{'it' if len(pids) == 1 else 'them'}. Call apply_change for each one (the developer decides), "
            "then give your final answer.")


_PHANTOM_TOOL = re.compile(r"no such tool|(tool|function)s? (isn'?t|is not|was not|wasn'?t|are not|aren'?t) available"
                           r"|not available in this session|(isn'?t|is not) available in this session", re.I)
_TOOL_NAMES = "find_text, key_history, search_log, propose_change, apply_change"


def completion_issue(toolbox, final_text: str) -> str | None:
    """What the run left unfinished, as a one-time reminder for the model, or None. Root cause seen in the
    golden set: through SubAPI's emulated tool calls the model sometimes reports a tool as unavailable
    without calling it (R06 baseline, R11 run 3), so a drafted change never reaches the developer gate."""
    pending = unfinished_proposals(toolbox)
    if pending:
        return finish_nudge(pending)
    if _PHANTOM_TOOL.search(final_text or ""):
        return (f"Your tools are all available: {_TOOL_NAMES}. No tool call failed in this run. Call the tool "
                "you need now, then give your final answer.")
    return None
