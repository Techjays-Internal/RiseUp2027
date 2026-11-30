"""Registry of agent implementations. All share the signature of raw_agent.run.

"pydantic" is the default. If its packages are missing or cannot be loaded,
the hand-written "raw" loop is used instead, so the agent always runs.
"""
from __future__ import annotations

from . import raw_agent

AGENTS = {"raw": raw_agent.run}
FRAMEWORK_ERROR = None
try:
    from . import pydantic_agent
    AGENTS["pydantic"] = pydantic_agent.run
except Exception as exc:  # ImportError, or a blocked native library on locked-down machines
    FRAMEWORK_ERROR = f"{exc.__class__.__name__}: {exc}"

DEFAULT_AGENT = "pydantic" if "pydantic" in AGENTS else "raw"


def get_agent(name: str | None = None):
    name = name or DEFAULT_AGENT
    if name not in AGENTS:
        reason = f" (pydantic is unavailable: {FRAMEWORK_ERROR})" if FRAMEWORK_ERROR else ""
        raise SystemExit(f"Unknown agent '{name}'. Choose from: {', '.join(sorted(AGENTS))}{reason}")
    return AGENTS[name]
