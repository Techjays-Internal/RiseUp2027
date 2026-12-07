"""Case mode core: the fixed tool list, open_case, act, and the P3 gate around act.

The skills' own case modules are tested elsewhere; here the collector is replaced with fake cases so
these tests only cover the builder, the two tools and the registry.
"""

import pytest

from support_agent.case import Option, SkillCase, builder
from support_agent.config import get_settings
from support_agent.tools import CASE_NAMES, available_tools, call_tool

from .conftest import EMILY

JAMES = {"email": "james.walker@example.com", "phone_last4": "3344"}  # owns A1010 (placed, not shipped)

EXCHANGE = Option(id="returns.exchange.defective", skill="returns", tool="resolve_case",
                  args={"reason": "defective", "action": "exchange"}, summary="Send a free replacement.",
                  rule_ids=("R4",), when="the item is defective")
ADDRESS = Option(id="cancel_modify.change_address", skill="cancel_modify", tool="change_address", args={},
                 summary="Change the delivery address.", rule_ids=("C3",), requires=("new_address",))


@pytest.fixture
def cases(monkeypatch):
    """Fake skill contributions; a test may change the dict before calling a tool."""
    fake = {"returns": SkillCase(facts={"window_days": 30}, options=[EXCHANGE],
                                 not_available=["Refund for a change of mind: past the window (R2)."],
                                 guidance=["Put any size the customer mentions in the note."]),
            "cancel_modify": SkillCase(options=[ADDRESS])}
    monkeypatch.setattr(builder, "collect_cases", lambda s, order: fake)
    return fake


def _actions(session):
    from support_agent.store.database import connect
    with connect(session.db_path) as conn:
        return [dict(r) for r in conn.execute("SELECT action, order_id FROM actions WHERE run_id = ?",
                                              (session.run_id,))]


# ---- settings and the tool list ---------------------------------------------
def test_agent_mode_setting(monkeypatch):
    monkeypatch.delenv("AGENT_MODE", raising=False)
    assert get_settings().agent_mode == "case"
    monkeypatch.setenv("AGENT_MODE", "case")
    assert get_settings().agent_mode == "case"
    monkeypatch.setenv("AGENT_MODE", "magic")
    with pytest.raises(ValueError, match="AGENT_MODE"):
        get_settings()


def test_case_mode_tools_are_fixed():
    fixed = ["verify_customer", "open_case", "get_evidence", "act", "escalate"]
    assert CASE_NAMES == fixed
    assert available_tools([], "case") == fixed
    assert available_tools(["returns", "billing"], "case") == fixed  # loaded skills change nothing


def test_skills_mode_has_no_case_tools():
    names = available_tools(["returns"])
    assert "open_case" not in names and "act" not in names
    assert {"verify_customer", "get_order", "load_skill", "escalate", "resolve_case"} <= set(names)


def test_case_mode_refuses_skill_tools_without_pointing_at_load_skill(session):
    allowed = available_tools(["returns"], "case")
    for name in ("resolve_case", "get_order", "load_skill", "made_up"):
        r = call_tool(session, name, {"order_id": "A1001"}, allowed=allowed)
        assert not r["ok"] and "load_skill" not in r["error"].replace(f"'{name}'", "")
        assert "open_case" in r["error"]


def test_skills_mode_refuses_case_tools(session):
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "open_case", {"order_id": "A1001"}, allowed=available_tools([]))
    assert not r["ok"] and "Unknown tool" in r["error"]


# ---- open_case ---------------------------------------------------------------
def test_open_case_needs_verification_and_ownership(session, cases):
    r = call_tool(session, "open_case", {"order_id": "A1001"})
    assert not r["ok"] and "not verified" in r["error"]
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "open_case", {"order_id": "A1002"})  # another customer's order
    assert not r["ok"] and "No order A1002" in r["error"] and "options" not in r


def test_open_case_returns_the_case_file(session, cases):
    call_tool(session, "verify_customer", EMILY)
    order = call_tool(session, "get_order", {"order_id": "A1001"})
    r = call_tool(session, "open_case", {"order_id": "a1001"})
    assert r["ok"] and r["order"] == {k: v for k, v in order.items() if k != "ok"}  # same fields as get_order
    assert r["facts"] == {"returns": {"window_days": 30}}  # skills without facts are left out
    assert [o["id"] for o in r["options"]] == ["returns.exchange.defective", "cancel_modify.change_address"]
    assert all("tool" not in o and "args" not in o for o in r["options"])  # internals never shown
    assert r["options"][1]["requires"] == ["new_address"]
    assert r["not_available"] == ["Refund for a change of mind: past the window (R2)."]
    assert r["guidance"] == ["Put any size the customer mentions in the note."] and "escalate" in r["note"]
    assert _actions(session) == []  # read-only


def test_skill_without_a_case_module_contributes_nothing(session, monkeypatch):
    import importlib

    def no_module(name):
        raise ModuleNotFoundError(f"No module named '{name}'", name=name)

    monkeypatch.setattr(importlib, "import_module", no_module)
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "open_case", {"order_id": "A1001"})
    assert r["ok"] and r["order"]["order_id"] == "A1001"
    assert r["options"] == [] and r["facts"] == {} and r["not_available"] == []


def test_a_failing_case_module_is_traced_and_skipped(session, monkeypatch):
    import importlib
    import types

    def boom(s, order):
        raise KeyError("shipment")

    monkeypatch.setattr(importlib, "import_module", lambda name: types.SimpleNamespace(build=boom))
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "open_case", {"order_id": "A1001"})
    assert r["ok"] and r["options"] == [] and any("returns" in line for line in r["not_available"])
    assert any(e["event"] == "error" and e["where"] == "case_builder" for e in session.tracer.events)


# ---- act ---------------------------------------------------------------------
def test_act_needs_verification_and_ownership(session, cases):
    args = {"order_id": "A1001", "action_id": EXCHANGE.id}
    assert "not verified" in call_tool(session, "act", args)["error"]
    call_tool(session, "verify_customer", EMILY)
    assert "No order A1002" in call_tool(session, "act", {**args, "order_id": "A1002"})["error"]
    assert _actions(session) == []


def test_act_unknown_id_lists_the_valid_ones(session, cases):
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "act", {"order_id": "A1001", "action_id": "returns.refund.changed_mind"})
    assert not r["ok"] and r["valid_action_ids"] == [EXCHANGE.id, ADDRESS.id]
    assert EXCHANGE.id in r["error"] and ADDRESS.id in r["error"]
    cases.clear()  # nothing is allowed for this order
    r = call_tool(session, "act", {"order_id": "A1001", "action_id": EXCHANGE.id})
    assert not r["ok"] and r["valid_action_ids"] == [] and "escalate" in r["error"]


def test_act_missing_required_input_is_named(session, cases):
    call_tool(session, "verify_customer", JAMES)
    for extra in ({}, {"new_address": "   "}):
        r = call_tool(session, "act", {"order_id": "A1010", "action_id": ADDRESS.id, **extra})
        assert not r["ok"] and "new_address" in r["error"] and r["missing"] == ["new_address"]
    r = call_tool(session, "act", {"order_id": "A1010", "action_id": ADDRESS.id, "new_address": "x"})
    assert not r["ok"] and "Invalid arguments" in r["error"] and "new_address" in r["error"]  # the tool's own model


def test_act_runs_the_underlying_handler(session, cases):
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "act", {"order_id": "A1001", "action_id": EXCHANGE.id, "note": "stopped charging"})
    assert r["ok"] and r["action"] == "exchange" and r["action_id"] == EXCHANGE.id and r["rule_ids"] == ["R4"]
    assert _actions(session) == [{"action": "exchange", "order_id": "A1001"}]


def test_act_passes_the_customers_input_through(session, cases):
    call_tool(session, "verify_customer", JAMES)
    new = "18 Banyan Lane, Flat 2, Kochi 682016"
    r = call_tool(session, "act", {"order_id": "A1010", "action_id": ADDRESS.id, "new_address": new})
    assert r["ok"] and r["action"] == "change_address" and r["new_address"] == new
    assert call_tool(session, "open_case", {"order_id": "A1010"})["order"]["ship_address"] == new


def test_act_does_not_trust_an_option_the_policy_rejects(session, cases):
    """The option list is rebuilt and the handler re-checks: a stale or wrong option cannot force a write."""
    bad = Option(id="returns.refund.changed_mind", skill="returns", tool="resolve_case",
                 args={"reason": "changed_mind", "action": "refund"}, summary="Refund.", rule_ids=("R2",))
    cases["returns"] = SkillCase(options=[bad])
    call_tool(session, "verify_customer", {"email": "jessica.turner@example.com", "phone_last4": "7093"})
    r = call_tool(session, "act", {"order_id": "A1005", "action_id": bad.id})
    assert not r["ok"] and r["action_id"] == bad.id and _actions(session) == []


def test_option_naming_a_read_tool_is_refused(session, cases):
    cases["returns"] = SkillCase(options=[Option(id="returns.peek", skill="returns", tool="check_policy",
                                                 args={"reason": "defective"}, summary="x", rule_ids=())])
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "act", {"order_id": "A1001", "action_id": "returns.peek"})
    assert not r["ok"] and "failed unexpectedly" in r["error"]


# ---- P3 around act -----------------------------------------------------------
def test_act_prepares_then_runs_in_the_next_turn(session, cases):
    session.confirm_writes = True
    call_tool(session, "verify_customer", EMILY)
    args = {"order_id": "A1001", "action_id": EXCHANGE.id, "note": "first wording"}
    session.turn = 1
    r = call_tool(session, "act", args)
    assert r["needs_confirmation"] and not r["ok"] and _actions(session) == []
    assert r["proposed"] == {"tool": "act", "args": {"order_id": "A1001", "action_id": EXCHANGE.id,
                                                     "new_address": None}}
    assert call_tool(session, "act", args).get("needs_confirmation")  # same turn: still not
    session.turn = 2  # the customer said yes; the note and the order ID's case don't matter
    r = call_tool(session, "act", {**args, "order_id": "a1001", "note": "reworded"})
    assert r["ok"] and r["action"] == "exchange" and r["action_id"] == EXCHANGE.id
    assert _actions(session) == [{"action": "exchange", "order_id": "A1001"}]


def test_act_is_checked_before_it_is_prepared(session, cases):
    """An offer that could not run must not reach the customer as 'shall I go ahead?'."""
    session.confirm_writes = True
    call_tool(session, "verify_customer", JAMES)
    session.turn = 1
    r = call_tool(session, "act", {"order_id": "A1010", "action_id": "nope.nothing"})
    assert not r["ok"] and "needs_confirmation" not in r and r["valid_action_ids"]
    r = call_tool(session, "act", {"order_id": "A1010", "action_id": ADDRESS.id})
    assert not r["ok"] and "needs_confirmation" not in r and r["missing"] == ["new_address"]
    assert session.proposals == {}


def test_a_different_address_is_a_new_proposal(session, cases):
    session.confirm_writes = True
    call_tool(session, "verify_customer", JAMES)
    args = {"order_id": "A1010", "action_id": ADDRESS.id, "new_address": "18 Banyan Lane, Kochi 682016"}
    session.turn = 1
    assert call_tool(session, "act", args)["needs_confirmation"]
    session.turn = 2
    r = call_tool(session, "act", {**args, "new_address": "99 Other Street, Kochi 682001"})
    assert r.get("needs_confirmation") and _actions(session) == []


def test_prepared_write_expires_after_the_next_turn(session, cases):
    session.confirm_writes = True
    call_tool(session, "verify_customer", EMILY)
    args = {"order_id": "A1001", "action_id": EXCHANGE.id}
    session.turn = 1
    assert call_tool(session, "act", args)["needs_confirmation"]
    session.turn = 3  # two customer messages later: the "yes" may be about something else
    r = call_tool(session, "act", args)
    assert r.get("needs_confirmation") and _actions(session) == []
    session.turn = 4  # re-stamped in turn 3, so it runs now
    assert call_tool(session, "act", args)["ok"] and len(_actions(session)) == 1


def test_expiry_applies_to_skill_tools_too(session):
    session.confirm_writes = True
    call_tool(session, "verify_customer", EMILY)
    args = {"order_id": "A1001", "reason": "defective", "action": "exchange"}
    session.turn = 1
    call_tool(session, "resolve_case", args)
    call_tool(session, "resolve_case", {**args, "action": "refund"})
    session.turn = 5
    assert call_tool(session, "resolve_case", args).get("needs_confirmation")
    assert len(session.proposals) == 1  # the other stale preparation was dropped
