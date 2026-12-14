"""The skill contract. A skill = instructions + tools + rules as code + a policy doc + eval cases."""

from __future__ import annotations

from dataclasses import dataclass

from ..tools.spec import ToolSpec


@dataclass(frozen=True)
class Skill:
    name: str            # what load_skill takes, e.g. "returns"
    summary: str         # one line in the catalogue the agent always sees (<= 120 chars)
    prompt: str          # instructions added to the system prompt while the skill is active
    tools: tuple[ToolSpec, ...]
    policy_doc: str      # path under docs/policies/, rule IDs match the skill's policy.py
    eval_file: str       # path under evals/cases/
