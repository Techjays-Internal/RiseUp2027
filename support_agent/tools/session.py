"""Per-conversation state shared by every tool call."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from ..observability.tracing import Tracer


@dataclass
class Session:
    """Who is verified, which skills are loaded, and which run we are in. One per conversation."""
    db_path: Path
    today: date
    tracer: Tracer
    verified_customer_id: str | None = None
    failed_verifications: int = 0
    active_skills: list[str] = field(default_factory=list)  # oldest first
    confirm_writes: bool = False  # P3 in code: set by the agent from CONFIRM_IN_CODE
    turn: int = 0                 # customer messages so far
    proposals: dict[str, int] = field(default_factory=dict)  # prepared write -> turn it was prepared in
    mode: str = "skills"          # "skills" or "case": set by the agent from AGENT_MODE

    @property
    def run_id(self) -> str:
        return self.tracer.run_id
