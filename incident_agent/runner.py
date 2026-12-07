"""Runs one investigation with the loop named by AGENT_LOOP.

- ``raw``: the week-1 loop written by hand (incident_agent/loop.py).
- ``pydantic``: the same agent on PydanticAI (incident_agent/agent.py).

Both return the same Trace, so run.py, the evals and --regrade work with either.
"""
from typing import Optional

from incident_agent.harness import load_tool_settings
from incident_agent.llm import LOOPS, ConfigError, LLMConfig, make_client
from incident_agent.loop import Trace
from incident_agent.tools import Incident


def run_investigation(config: LLMConfig, loop: str, incident: Incident, report: Optional[str] = None,
                      max_steps: int = 15, history: Optional[str] = None) -> Trace:
    """One investigation, or (with ``history``, a saved conversation) a follow-up question in ``report``."""
    if loop == 'raw':
        from incident_agent.loop import investigate
        return investigate(make_client(config), config.model, incident, report=report, max_steps=max_steps,
                           backend=config.backend, tool_settings=load_tool_settings(), history=history)
    if loop == 'pydantic':
        from incident_agent.agent import investigate   # imported here so the raw loop works without pydantic_ai
        return investigate(config, incident, report=report, max_steps=max_steps,
                           tool_settings=load_tool_settings(), history=history)
    raise ConfigError(f"AGENT_LOOP must be one of {', '.join(LOOPS)}, not {loop!r}")
