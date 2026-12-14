"""Fault injection: break a tool or the model on purpose to test the harness.

Set INBOXGUARD_FAULT to a comma-separated list of target=mode pairs, for example
    INBOXGUARD_FAULT="check_link=crash"
    INBOXGUARD_FAULT="llm=flaky,check_sender=empty"

Tool modes:  crash (raises), empty (returns {}), malformed (returns a string), slow (exceeds the time limit),
             inject (a normal result plus a planted instruction: prompt injection through a tool result),
             nonjson (a normal result plus values JSON cannot hold: a date, bytes, a set)
Model modes: flaky (every other call fails), down (every call fails), badjson (every other reply is prose)

Unset in normal use; run_faults.py sets it per scenario.
"""

import itertools
import os
import threading

_counter = itertools.count(1)
_lock = threading.Lock()


def active() -> dict[str, str]:
    raw = os.getenv("INBOXGUARD_FAULT", "")
    return dict(p.split("=", 1) for p in raw.replace(" ", "").split(",") if "=" in p)


def mode(target: str) -> str | None:
    return active().get(target)


def odd_call() -> bool:
    """True on calls 1, 3, 5, ... so 'flaky' faults fail once, then a retry succeeds."""
    with _lock:
        return next(_counter) % 2 == 1
