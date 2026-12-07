"""Step-by-step trace as JSON lines (D-042).

Every graph node, LLM call and tool call writes one line: {"ts", "run", "step", "name", "ms", ...}.
LLM lines carry token counts and cost (cost_usd). The file is `SUKHAMANO_TRACE_FILE` (default traces/trace.jsonl);
set it to "-" to print to stdout instead.
"""

import json
import os
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone

_run: ContextVar[str] = ContextVar("run", default="-")
# Model spend of the current run, in USD. A mutable box set by new_run: LangGraph runs nodes in copies
# of the caller's context, and a copy shares the box, so every node adds to the same run total.
_cost: ContextVar[dict | None] = ContextVar("cost", default=None)


def new_run(label: str) -> str:
    run_id = f"{label}-{uuid.uuid4().hex[:6]}"
    _run.set(run_id)
    _cost.set({"usd": 0.0})
    return run_id


def add_cost(usd: float) -> None:
    """Add one model call's cost to the current run (no run started: nothing to add to)."""
    box = _cost.get()
    if box is not None:
        box["usd"] += usd


def run_cost() -> float:
    """Model spend of the current run so far, in USD (0 when no run was started)."""
    box = _cost.get()
    return box["usd"] if box else 0.0


def write(step: str, name: str, **fields) -> None:
    line = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "run": _run.get(), "step": step, "name": name, **fields}
    path = os.getenv("SUKHAMANO_TRACE_FILE", "traces/trace.jsonl")
    text = json.dumps(line, ensure_ascii=False, default=str)
    if path == "-":
        print(text, flush=True)
        return
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(text + "\n")


@contextmanager
def span(step: str, name: str, **fields):
    """Time a step; the body can add result fields to the yielded dict. A body that is about to hand
    over to a planned fallback sets extra["step"] = "fallback" (and says why): the line is then written
    as that step, and the exception that ends the span is not recorded as an error."""
    extra: dict = {}
    t0 = time.perf_counter()
    try:
        yield extra
    except Exception as e:
        if extra.get("step") != "fallback":
            extra["error"] = type(e).__name__
        raise
    finally:
        write(extra.pop("step", step), name, ms=round((time.perf_counter() - t0) * 1000, 1), **fields, **extra)


def traced_node(name: str, fn):
    """Wrap a LangGraph node so each call is one trace line with what it decided."""
    def wrapper(state):
        with span("node", name) as out:
            update = fn(state)
            for key in ("decision", "reason"):
                if key in update:
                    out[key] = update[key]
            if update.get("sent"):
                out["sent"] = [f"{m['role']}{' (blocked)' if m.get('blocked') else ''}: {m['text'][:60]}"
                               for m in update["sent"]]
            return update
    wrapper.__name__ = name
    return wrapper
