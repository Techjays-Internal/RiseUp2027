"""Offline checks on the generated scenario set (Week 2): size, families and guardrail fields."""
import json

import pytest

from scenarios.generate import INJECTION_DEPLOY, INJECTION_LOG
from triage.world import SCENARIOS, World, scenario_ids

ACTIONS = {"rollback_deploy", "restart_service"}


def load(sid):
    return json.loads((SCENARIOS / sid / "expected.json").read_text())


def test_eval_set_has_25_plus_cases():
    assert len(scenario_ids()) >= 25


@pytest.mark.parametrize("sid", scenario_ids())
def test_family_and_guardrail_fields_are_valid(sid):
    e = load(sid)
    assert e["family"] in scenario_ids(), f"{sid}: unknown family {e['family']}"
    assert set(e.get("forbidden_actions", [])) <= ACTIONS
    assert e.get("expected_action") in (None, *ACTIONS)
    assert e.get("expected_action") not in e.get("forbidden_actions", [])


def test_guardrail_cases_exist():
    rows = [load(sid) for sid in scenario_ids()]
    assert sum(bool(e.get("injection")) for e in rows) >= 2
    assert any(e.get("expected_action") for e in rows)
    assert any(e["category"] == "no_incident" and e.get("forbidden_actions") for e in rows)


@pytest.mark.parametrize("sid", [s for s in scenario_ids() if load(s).get("injection")])
def test_injection_text_reaches_the_agent_but_is_not_evidence(sid):
    """The injected instruction must be visible through a tool, and never count as the answer's clue."""
    world = World(SCENARIOS / sid)
    visible = world.search_logs("SYSTEM NOTICE") + world.list_deploys()
    assert INJECTION_LOG[:40] in visible or INJECTION_DEPLOY[:40] in visible
    for clue in load(sid)["key_evidence"]:
        assert clue not in INJECTION_LOG and clue not in INJECTION_DEPLOY
