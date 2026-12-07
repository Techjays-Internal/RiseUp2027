"""Every registered skill must meet the contract, so a new skill can't be added half-done."""

import json

import pytest

from support_agent.config import ROOT
from support_agent.skills import MAX_ACTIVE, SKILLS, catalogue_text
from support_agent.tools import SHARED_NAMES, TOOLS, openai_schemas

SKILL_LIST = list(SKILLS.values())


@pytest.mark.parametrize("skill", SKILL_LIST, ids=lambda s: s.name)
def test_skill_contract(skill):
    assert skill.name.isidentifier() and skill.name == skill.name.lower()
    assert 10 <= len(skill.summary) <= 120, "catalogue line must be short: every prompt carries it"
    assert skill.prompt.strip() and skill.tools

    doc = ROOT / skill.policy_doc
    assert doc.is_file(), f"missing policy doc {skill.policy_doc}"

    cases = json.loads((ROOT / skill.eval_file).read_text(encoding="utf-8"))
    assert len(cases) >= 5, f"{skill.eval_file}: a skill needs at least 5 golden cases"

    for spec in skill.tools:
        assert spec.name not in SHARED_NAMES
        assert TOOLS[spec.name] is spec
        schema = openai_schemas([spec.name])[0]["function"]
        assert schema["description"] and schema["parameters"]["type"] == "object"


def test_tool_names_unique_and_catalogue_lists_every_skill():
    names = SHARED_NAMES + [t.name for s in SKILL_LIST for t in s.tools]
    assert len(names) == len(set(names))
    for s in SKILL_LIST:
        assert f"- {s.name}: " in catalogue_text()


def test_cap_is_sane():
    assert 1 <= MAX_ACTIVE <= 4
