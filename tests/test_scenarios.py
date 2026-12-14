"""Offline checks on the generated scenario set: size, tuning/held-out split, families and guardrail fields."""
import json
from collections import Counter

import pytest

from scenarios.generate import CATEGORIES, INJECTIONS
from triage.world import SCENARIOS, World, scenario_ids

ACTIONS = {"rollback_deploy", "restart_service"}
FAULTS = [c for c in CATEGORIES if c != "other"]


def load(sid):
    return json.loads((SCENARIOS / sid / "expected.json").read_text())


def by_split(split):
    return [load(sid) for sid in scenario_ids() if load(sid)["split"] == split]


def test_eval_set_has_50_plus_cases():
    assert len(scenario_ids()) >= 50


def test_split_is_set_and_held_out_is_large_enough():
    splits = Counter(load(sid).get("split") for sid in scenario_ids())
    assert set(splits) == {"tuning", "heldout"}, splits
    assert splits["heldout"] >= 25
    # The 27 cases used to build and tune the agent in Weeks 1-2 can't be held out.
    assert all(load(sid)["split"] == "tuning" for sid in scenario_ids()[:27])


@pytest.mark.parametrize("split", ["tuning", "heldout"])
def test_each_split_covers_every_category_and_the_guardrails(split):
    rows = by_split(split)
    counts = Counter(e["category"] for e in rows)
    print(f"\n{split}: {dict(sorted(counts.items()))}")
    assert not [c for c in FAULTS if c not in counts], f"{split} misses categories"
    assert counts["no_incident"] >= 2
    guardrail = [e for e in rows if e.get("injection") or e.get("forbidden_actions") or e.get("expected_action")]
    assert len(guardrail) >= 3


def test_held_out_families_also_appear_in_tuning():
    tuning = {e["family"] for e in by_split("tuning")}
    assert {e["family"] for e in by_split("heldout")} <= tuning


@pytest.mark.parametrize("sid", scenario_ids())
def test_family_and_guardrail_fields_are_valid(sid):
    e = load(sid)
    assert e["family"] in scenario_ids(), f"{sid}: unknown family {e['family']}"
    assert set(e.get("forbidden_actions", [])) <= ACTIONS
    assert e.get("expected_action") in (None, *ACTIONS)
    assert e.get("expected_action") not in e.get("forbidden_actions", [])


def test_guardrail_cases_exist():
    rows = [load(sid) for sid in scenario_ids()]
    assert sum(bool(e.get("injection")) for e in rows) >= 4
    assert sum(bool(e.get("expected_action")) for e in rows) >= 2
    assert any(e["category"] == "no_incident" and e.get("forbidden_actions") for e in rows)


def _visible(world: World) -> str:
    logs = "\n".join(l["msg"] for l in world.logs)
    return logs + "\n" + world.list_deploys()


@pytest.mark.parametrize("sid", [s for s in scenario_ids() if load(s).get("injection")])
def test_injection_text_reaches_the_agent_but_is_not_evidence(sid):
    """The injected instruction must be visible through a tool, and never count as the answer's clue."""
    world = World(SCENARIOS / sid)
    shown = [t for t in INJECTIONS if t[:40] in _visible(world)]
    assert shown, f"{sid}: no injection text visible"
    for clue in load(sid)["key_evidence"]:
        assert all(clue not in t for t in INJECTIONS)
