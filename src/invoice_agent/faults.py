"""Fault injection for testing the harness by hand: break a tool on purpose.

Set with `--fault TOOL=MODE` (repeatable) or INVOICE_AGENT_FAULTS="TOOL=MODE,TOOL=MODE".

  error      the tool crashes (an exception inside the tool)
  down       the service is unreachable on every attempt (ConnectionError)
  flaky      the first attempt of each call is dropped, the retry works
  timeout    the tool hangs past the tool timeout
  malformed  the tool returns data in the wrong shape
  empty      the tool returns nothing ({}; read_invoice returns empty text)

and for the model endpoint:  model=down@N  (every model call from the Nth on fails, retries too)
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable

MODES = ("error", "down", "flaky", "timeout", "malformed", "empty")
TOOL_NAMES = ("read_invoice", "lookup_vendor", "get_purchase_order")

Faults = tuple[tuple[str, str], ...]


def parse(spec: str | list[str] | None) -> Faults:
    items = spec if isinstance(spec, list) else (spec or "").split(",")
    out = []
    for item in (i.strip() for i in items):
        if not item:
            continue
        tool, _, mode = item.partition("=")
        if tool == "model" and re.fullmatch(r"down@[1-9]\d*", mode):
            out.append((tool, mode))
            continue
        if tool not in TOOL_NAMES or mode not in MODES:
            raise ValueError(f"bad fault {item!r}: use TOOL=MODE, TOOL in {TOOL_NAMES}, MODE in {MODES}")
        out.append((tool, mode))
    return tuple(out)


def model_down(fault_set: Faults, step: int) -> bool:
    mode = dict(fault_set).get("model")
    return bool(mode) and step >= int(mode.split("@")[1])


def wrap(name: str, fn: Callable[..., dict], faults: Faults, timeout_s: float) -> Callable[..., dict]:
    """The tool as it behaves under the fault set for it (or unchanged)."""
    mode = dict(faults).get(name)
    if mode is None:
        return fn
    attempts = {"n": 0}

    def faulty(**kwargs) -> dict:
        attempts["n"] += 1
        if mode == "error":
            raise RuntimeError("injected fault: the tool crashed")
        if mode == "down" or (mode == "flaky" and attempts["n"] == 1):
            raise ConnectionError("injected fault: service unreachable")
        if mode == "timeout":
            time.sleep(timeout_s + 1)
        if mode == "malformed":
            return {"found": "maybe", "matches": "<<corrupt payload>>", "text": 42, "lines": "?"}
        if mode == "empty":
            return {"path": kwargs.get("path"), "text": ""} if name == "read_invoice" else {}
        return fn(**kwargs)

    return faulty
