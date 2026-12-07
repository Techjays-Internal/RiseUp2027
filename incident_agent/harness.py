"""The harness around every tool call: timeout, retries with backoff, and a catch-all.

    outcome = call_tool(incident, 'query_logs', {'contains': 'broker'}, settings)

``call_tool`` never raises. It returns a ``ToolOutcome`` of one of three kinds:

- ``ok``:       the result, to send to the model.
- ``bad_call``: the model's call was wrong (bad arguments, unknown tool). The model must fix it.
- ``failed``:   the tool failed (timed out, still failing after retries, crashed, data missing).
                Not the model's fault: the message says what happened and what to do next.

What is retried: only ``TransientToolError`` (it may go away), up to ``max_retries`` times,
waiting ``backoff * 2**(retry-1)`` seconds in between (0.5 s, then 1 s). A timeout is not
retried: a query that was too slow will most likely be slow again, so the model is told to
narrow it. A stack trace never reaches the model.

Faults: the failure fixtures carry a ``faults.json`` (see the design doc,
docs/superpowers/specs/2026-12-10-tuesday-harden-tools-design.md). Only this module applies
them, per attempt, counting from 1 for each new ``Incident``. The model never sees them.

Timeouts: the raw loop passes ``timeout`` and the tool runs in a daemon thread that is
abandoned if it takes too long (Python cannot kill a thread). The PydanticAI loop passes
``timeout=None`` and uses PydanticAI's own ``tool_timeout`` instead.
"""
import json
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from incident_agent.tools import ToolError, ToolTimeout, ToolUnavailable, TransientToolError, run_tool

HANG_SECONDS = 60          # upper bound of a "hang" fault, so an abandoned thread ends eventually
MAX_ERROR_CHARS = 200      # '<Type>: <message>' of an internal error the model sees, at most


@dataclass(frozen=True)
class ToolSettings:
    timeout: Optional[float] = 10.0
    max_retries: int = 2
    backoff: float = 0.5
    max_cost_usd: Optional[float] = 0.50   # per run: past it, stop investigating and write the report


def load_tool_settings(env=None) -> ToolSettings:
    env = os.environ if env is None else env
    return ToolSettings(timeout=float(env.get('TOOL_TIMEOUT_SECONDS', '10')),
                        max_retries=int(env.get('TOOL_MAX_RETRIES', '2')),
                        backoff=float(env.get('TOOL_BACKOFF_SECONDS', '0.5')),
                        max_cost_usd=float(env.get('MAX_COST_USD', '0.50')))


REPEAT_MESSAGE = ('You already called {tool} with these arguments. Use that result, or try a different query. '
                  'Calling it again ends the investigation.')
REPEAT_STOP = 3   # the 2nd identical call is warned, the 3rd stops the investigation


class RepeatGuard:
    """Counts identical tool calls in one run (same tool, same arguments, key order ignored).

    A call counts as a repeat only while the model still has the earlier result in full:
    - the earlier identical call succeeded (a failed one left nothing to reuse), and
    - that result was small (never shortened) or is from the last ``keep_rounds`` model turns.
    Old long results are cut down with "run the query again if you need it", so asking again then is
    what we told the model to do, not a loop."""

    def __init__(self, keep_rounds: int = 2):
        self.keep_rounds = keep_rounds
        self.last: Dict[str, Tuple[int, bool]] = {}   # key -> (round of the last success, result was long)
        self.repeats: Dict[str, int] = {}

    @staticmethod
    def _key(name: str, arguments: dict) -> str:
        return name + json.dumps(arguments, sort_keys=True, default=str)

    def check(self, name: str, arguments: dict, round_: int) -> int:
        """1 for a call to run; 2, 3, ... for a repeat of a result the model still has."""
        key = self._key(name, arguments)
        if key not in self.last:
            return 1
        last_round, long_result = self.last[key]
        if long_result and round_ - last_round >= self.keep_rounds:
            self.repeats.pop(key, None)   # the model only has a shortened copy now: running it again is fine
            return 1
        self.repeats[key] = self.repeats.get(key, 1) + 1
        return self.repeats[key]

    def record_success(self, name: str, arguments: dict, round_: int, long_result: bool) -> None:
        self.last[self._key(name, arguments)] = (round_, long_result)


def cost_cap_reached(trace, settings: 'ToolSettings') -> bool:
    """True once the run has spent its budget. An unknown cost (no price for the model) never trips it."""
    cap = settings.max_cost_usd
    return cap is not None and trace.cost_usd is not None and trace.cost_usd >= cap


@dataclass
class ToolOutcome:
    result: Any = None
    error: Optional[str] = None
    kind: str = 'ok'           # 'ok' | 'bad_call' | 'failed'
    attempts: int = 0
    timed_out: bool = False
    retry_errors: List[str] = field(default_factory=list)

    def trace_fields(self) -> Dict[str, Any]:
        return {'attempts': self.attempts, 'timed_out': self.timed_out, 'retry_errors': list(self.retry_errors)}


def timeout_message(name: str, seconds: float) -> str:
    return (f"{name} timed out after {seconds:g} s. Narrow the query (shorter start/end window, a 'contains' "
            'filter, or a smaller limit) and try again.')


def _one_line(exc: BaseException) -> str:
    """'<Type>: <message>' as one line of at most MAX_ERROR_CHARS. A traceback anywhere in the message
    is dropped, keeping the text before it and its last line (the error itself)."""
    text = exc.args[0] if len(exc.args) == 1 and isinstance(exc.args[0], str) else str(exc)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    start = next((i for i, line in enumerate(lines) if line.startswith('Traceback')), None)
    if start is not None:
        lines = lines[:start] + (lines[-1:] if len(lines) > start + 1 else [])
    text = ' '.join(lines)
    text = f'{type(exc).__name__}: {text}' if text else type(exc).__name__
    return text if len(text) <= MAX_ERROR_CHARS else text[:MAX_ERROR_CHARS - 1] + '…'


def _release_event(incident) -> threading.Event:
    return incident.__dict__.setdefault('fault_release', threading.Event())


def release_hangs(incident) -> None:
    """Ends every hang fault of this incident. Each loop calls it when the run ends: a hung thread must
    not outlive the run (PydanticAI's tool threads are not daemons and would hold up process exit)."""
    _release_event(incident).set()


def _apply_fault(incident, name: str) -> None:
    """Counts this attempt and hangs or fails if the incident's faults.json says so."""
    fault = (getattr(incident, 'faults', None) or {}).get(name)
    if not fault:
        return
    counts = incident.__dict__.setdefault('fault_calls', {})
    counts[name] = attempt = counts.get(name, 0) + 1
    if attempt in fault.get('hang_on_calls', []):
        _release_event(incident).wait(HANG_SECONDS)
    if fault.get('fail_always') or attempt in fault.get('fail_on_calls', []):
        raise TransientToolError(fault.get('error', 'Connection reset by peer'))


def _attempt(incident, name: str, arguments: dict) -> Any:
    _apply_fault(incident, name)
    return run_tool(incident, name, arguments)


def _run_with_timeout(incident, name: str, arguments: dict, timeout: Optional[float]) -> Any:
    if timeout is None:
        return _attempt(incident, name, arguments)
    box: Dict[str, Any] = {}

    def target():
        try:
            box['result'] = _attempt(incident, name, arguments)
        except BaseException as exc:   # handed to the caller's thread below
            box['error'] = exc

    thread = threading.Thread(target=target, name=f'tool-{name}', daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise ToolTimeout(timeout_message(name, timeout))
    if 'error' in box:
        raise box['error']
    return box['result']


def call_tool(incident, name: str, arguments: dict, settings: ToolSettings, sleep=time.sleep) -> ToolOutcome:
    outcome = ToolOutcome()
    while True:
        outcome.attempts += 1
        try:
            outcome.result = _run_with_timeout(incident, name, arguments, settings.timeout)
            return outcome
        except ToolTimeout as exc:
            outcome.kind, outcome.error, outcome.timed_out = 'failed', str(exc), True
            return outcome
        except TransientToolError as exc:
            outcome.retry_errors.append(str(exc))
            retry = len(outcome.retry_errors)
            if retry > settings.max_retries:
                outcome.kind = 'failed'
                outcome.error = (f'{name} is unavailable after {outcome.attempts} attempts (last error: {exc}). '
                                 'Continue with the other tools and say in the report what could not be checked.')
                return outcome
            sleep(settings.backoff * 2 ** (retry - 1))
        except ToolUnavailable as exc:
            outcome.kind, outcome.error = 'failed', str(exc)
            return outcome
        except ToolError as exc:
            outcome.kind, outcome.error = 'bad_call', str(exc)
            return outcome
        except Exception as exc:   # anything else is a bug in the tool: one line, no traceback
            outcome.kind = 'failed'
            outcome.error = (f'{name} failed with an internal error ({_one_line(exc)}). '
                             'Try a different query or another tool.')
            return outcome
