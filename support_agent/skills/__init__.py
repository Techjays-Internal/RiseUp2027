"""Skill registry. To add a skill: create skills/<name>/ (see base.Skill), add it to _ALL below,
write docs/policies/<name>.md and evals/cases/<name>.json. tests/test_skill_contract.py checks the rest."""

from __future__ import annotations

from .base import Skill
from .billing import SKILL as BILLING
from .claims import SKILL as CLAIMS
from .cancel_modify import SKILL as CANCEL_MODIFY
from .delivery import SKILL as DELIVERY
from .returns import SKILL as RETURNS

_ALL: list[Skill] = [RETURNS, DELIVERY, CANCEL_MODIFY, BILLING, CLAIMS]

SKILLS: dict[str, Skill] = {s.name: s for s in _ALL}
MAX_ACTIVE = 3  # bounds prompt size and tool count however many skills exist


def catalogue_text() -> str:
    return "\n".join(f"- {s.name}: {s.summary}" for s in _ALL)


def tool_owner() -> dict[str, str]:
    """tool name -> skill name, for every skill tool."""
    return {t.name: s.name for s in _ALL for t in s.tools}


__all__ = ["MAX_ACTIVE", "SKILLS", "Skill", "catalogue_text", "tool_owner"]
