"""Agent engines. Each exposes run_agent(invoice_path, settings, on_event=None) -> Trace."""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module

from ..config import Settings
from ..trace import Trace

DEFAULT_ENGINE = "langgraph"

ENGINES = {
    "raw": "invoice_agent.raw_loop",
    "langgraph": "invoice_agent.engines.langgraph_agent",
}


def get_engine(name: str) -> Callable[..., Trace]:
    if name not in ENGINES:
        raise ValueError(f"unknown engine '{name}'; choose from {', '.join(ENGINES)}")
    return import_module(ENGINES[name]).run_agent  # imported lazily


__all__ = ["DEFAULT_ENGINE", "ENGINES", "Settings", "get_engine"]
