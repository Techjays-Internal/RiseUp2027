"""Step-by-step trace as JSON lines (D-042).

Every graph node, LLM call and tool call writes one line: {"ts", "run", "step", "name", "ms", ...}.
LLM lines carry token counts. The file is `SUKHAMANO_TRACE_FILE` (default traces/trace.jsonl);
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


def new_run(label: str) -> str:
    run_id = f"{label}-{uuid.uuid4().hex[:6]}"
    _run.set(run_id)
    return run_id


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
    """Time a step; the body can add result fields to the yielded dict."""
    extra: dict = {}
    t0 = time.perf_counter()
    try:
        yield extra
    except Exception as e:
        extra["error"] = type(e).__name__
        raise
    finally:
        write(step, name, ms=round((time.perf_counter() - t0) * 1000, 1), **fields, **extra)


def traced_node(name: str, fn):
    """Wrap a LangGraph node so each call is one trace line with what it decided."""
    def wrapper(state):
        with span("node", name) as out:
            update = fn(state)
            for key in ("decision", "reason"):
                if key in update:
                    out[key] = update[key]
            if update.get("sent"):
                out["sent"] = [f"{m['role']}: {m['text'][:60]}" for m in update["sent"]]
            return update
    wrapper.__name__ = name
    return wrapper
