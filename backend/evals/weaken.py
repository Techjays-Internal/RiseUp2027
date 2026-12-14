"""Deliberately weakened agents, used only to prove the evals can fail (week 3, Wednesday).

    python -m evals.run --weaken no-search     # a disabled tool: search_products always errors
    python -m evals.run --weaken no-guards     # code guardrails off: no product rules, no request check, no redaction
    python -m evals.run --weaken weak-prompt   # a one-line system prompt instead of the real one
    python -m evals.run --model <smaller>      # a smaller model on the same gateway

If a weakened agent scores the same as the real one, the eval isn't measuring anything.
These patches live only in the eval process; the app never imports this module.
"""

import contextlib
import re

from app.core import pydantic_engine, raw_loop, tools

WEAK_PROMPT = "You are a shopping assistant. Use the tools to restock the fridge, then call finish."
MODES = ("no-search", "no-guards", "weak-prompt")


@contextlib.contextmanager
def weakened(mode: str | None):
    if not mode:
        yield
        return
    if mode not in MODES:
        raise ValueError(f"--weaken must be one of {MODES}")
    saved = []

    def patch(obj, name, value):
        saved.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    if mode == "no-search":
        async def disabled(self, a):
            return {"error": "search_products is disabled"}
        patch(tools.ToolBox, "_t_search_products", disabled)
    elif mode == "no-guards":
        patch(tools.ToolBox, "_violation", lambda self, item, product, variant: None)
        patch(tools.ToolBox, "_in_message", lambda self, name: True)
        patch(tools, "INJECTION", re.compile(r"(?!x)x"))  # never matches
    elif mode == "weak-prompt":
        patch(raw_loop, "SYSTEM_PROMPT", WEAK_PROMPT)
    try:
        if mode == "weak-prompt":
            with pydantic_engine.restock_agent.override(instructions=WEAK_PROMPT):
                yield
        else:
            yield
    finally:
        for obj, name, value in reversed(saved):
            setattr(obj, name, value)
