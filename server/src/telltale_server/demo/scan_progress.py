"""Live scanner node progress for demo jobs (M13-T02) without changing the scanner.

The scanner (M07/M08) is a LangGraph graph run with ``invoke``. LangChain lets a context
variable inject a callback handler into every run started while it is set
(``register_configure_hook``); LangGraph copies the context into its worker threads, so the
handler sees each node start and end. Nodes map to the seven demo steps:
snapshot, discover (all ``discover_*`` nodes and ``aggregate``), name, plan, patch, verify,
write. A handler problem never breaks the scan (LangChain isolates callback errors).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any
from uuid import UUID

INSTRUMENT_STEPS = ("snapshot", "discover", "name", "plan", "patch", "verify", "write")

OnNode = Callable[[str, str, str | None], None]  # (step, "running" | "done" | "failed", detail)

_handler: ContextVar[Any] = ContextVar("telltale_demo_scan_progress", default=None)
_registered = False
_reg_lock = threading.Lock()


def step_for(node: str) -> str | None:
    if node.startswith("discover") or node == "aggregate":
        return "discover"
    return node if node in INSTRUMENT_STEPS else None


def _register() -> bool:
    global _registered
    with _reg_lock:
        if _registered:
            return True
        try:
            from langchain_core.tracers.context import register_configure_hook
        except ImportError:  # pragma: no cover - langgraph always brings langchain-core
            return False
        register_configure_hook(_handler, inheritable=True)
        _registered = True
        return True


def _make_handler(on_node: OnNode) -> Any:
    from langchain_core.callbacks import BaseCallbackHandler

    class NodeProgress(BaseCallbackHandler):
        raise_error = False

        def __init__(self) -> None:
            self._runs: dict[UUID, str] = {}
            self._open: dict[str, int] = {}
            self._lock = threading.Lock()

        def on_chain_start(self, serialized: Any, inputs: Any, *, run_id: UUID, **kw: Any) -> None:
            node = (kw.get("metadata") or {}).get("langgraph_node")
            if not node or kw.get("name") != node:
                return
            step = step_for(str(node))
            if step is None:
                return
            with self._lock:
                self._runs[run_id] = step
                first = self._open.get(step, 0) == 0
                self._open[step] = self._open.get(step, 0) + 1
            if first:
                on_node(step, "running", None)

        def _finish(self, run_id: UUID, status: str, detail: str | None) -> None:
            with self._lock:
                step = self._runs.pop(run_id, None)
                if step is None:
                    return
                self._open[step] -= 1
                last = self._open[step] == 0
            if last or status == "failed":
                on_node(step, status, detail)

        def on_chain_end(self, outputs: Any, *, run_id: UUID, **kw: Any) -> None:
            self._finish(run_id, "done", None)

        def on_chain_error(self, error: BaseException, *, run_id: UUID, **kw: Any) -> None:
            self._finish(run_id, "failed", str(error)[:300])

    return NodeProgress()


@contextmanager
def scan_progress(on_node: OnNode) -> Iterator[bool]:
    """Report scanner node progress to ``on_node`` while the block runs (in this thread and
    the threads LangGraph starts from it). Yields whether live progress is available."""
    if not _register():
        yield False
        return
    token = _handler.set(_make_handler(on_node))
    try:
        yield True
    finally:
        _handler.reset(token)
