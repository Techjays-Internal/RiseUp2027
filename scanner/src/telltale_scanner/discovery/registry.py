"""Registry of the eight discovery agents (M07-T03); each runs as a parallel graph branch."""

from __future__ import annotations

from collections.abc import Callable

from telltale_core.models import AgentReport
from telltale_scanner.discovery import (
    call_sites,
    frameworks,
    llm_endpoints,
    prompts,
    secrets,
    sinks,
    tools,
    topology,
)
from telltale_scanner.discovery.common import DiscoveryContext

# name -> agent; each runs as its own parallel branch of the scan graph.
AGENTS: dict[str, Callable[[DiscoveryContext], AgentReport]] = {
    "frameworks": frameworks.run,
    "call_sites": call_sites.run,
    "llm_endpoints": llm_endpoints.run,
    "tools": tools.run,
    "topology": topology.run,
    "sinks": sinks.run,
    "prompts": prompts.run,
    "secrets": secrets.run,
}

__all__ = ["AGENTS", "DiscoveryContext"]
