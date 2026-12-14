"""Tool guards: identity, ownership, policy in code, validation, idempotency, tracing."""

from support_agent.tools import call_tool, openai_schemas

from .conftest import EMILY


def test_order_tools_require_verification(session):
    for name, args in [("get_order", {"order_id": "A1001"}),
                       ("check_policy", {"order_id": "A1001", "reason": "defective"}),
                       ("resolve_case", {"order_id": "A1001", "reason": "defective", "action": "exchange"})]:
        r = call_tool(session, name, args)
        assert not r["ok"] and "not verified" in r["error"]


def test_verification_returns_customer_orders(session):
    r = call_tool(session, "verify_customer", {"email": "EMILY.CARTER@example.com", "phone_last4": "4471"})
    assert r["ok"] and r["customer_id"] == "C001"
    assert [o["id"] for o in r["orders"]] == ["A1001"]
    assert session.verified_customer_id == "C001"


def test_wrong_phone_digits_rejected_and_locked_after_three(session):
    for _ in range(3):
        r = call_tool(session, "verify_customer", {"email": EMILY["email"], "phone_last4": "0000"})
        assert not r["ok"]
    r = call_tool(session, "verify_customer", EMILY)  # correct now, but locked out
    assert not r["ok"] and "Too many" in r["error"]
    assert session.verified_customer_id is None


def test_cannot_see_other_customers_orders(session):
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "get_order", {"order_id": "A1002"})  # belongs to Michael
    assert not r["ok"] and "No order A1002" in r["error"]


def test_get_order_facts(session):
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "get_order", {"order_id": "a1001"})  # case-insensitive
    assert r["ok"] and r["days_since_delivery"] == 19 and r["opened"] is True
    assert r["replacement_in_stock"] is True and r["already_resolved"] is None


def test_policy_enforced_in_code(session):
    call_tool(session, "verify_customer", {"email": "jessica.turner@example.com", "phone_last4": "7093"})
    r = call_tool(session, "resolve_case", {"order_id": "A1005", "reason": "changed_mind", "action": "refund"})
    assert not r["ok"] and "does not allow" in r["error"] and r["allowed_actions"] == []


def test_exchange_is_recorded(session):
    call_tool(session, "verify_customer", EMILY)
    r = call_tool(session, "resolve_case", {"order_id": "A1001", "reason": "defective", "action": "exchange"})
    assert r["ok"] and r["action"] == "exchange" and r["rule_ids"] == ["R4"]


def test_escalation_always_allowed(session):
    call_tool(session, "verify_customer", {"email": "jessica.turner@example.com", "phone_last4": "7093"})
    r = call_tool(session, "escalate", {"order_id": "A1009", "topic": "parcel never arrived",
                                        "summary": "Shows delivered, customer says it never arrived."})
    assert r["ok"] and r["action"] == "escalate" and r["order_id"] == "A1009"


def test_escalation_without_order_or_verification(session):
    r = call_tool(session, "escalate", {"topic": "update phone number",
                                        "summary": "Wants a new phone number on file."})
    assert r["ok"] and r["order_id"] is None
    from support_agent.store.database import connect
    with connect(session.db_path) as conn:
        row = dict(conn.execute("SELECT action, order_id, customer_id, reason FROM actions WHERE run_id = ?",
                                (session.run_id,)).fetchone())
    assert row == {"action": "escalate", "order_id": None, "customer_id": None, "reason": "update phone number"}


def test_escalation_with_order_still_checks_identity(session):
    r = call_tool(session, "escalate", {"order_id": "A1009", "topic": "missing", "summary": "Never arrived."})
    assert not r["ok"] and "not verified" in r["error"]


def test_big_refund_goes_to_approval_and_only_once(session):
    call_tool(session, "verify_customer", {"email": "sarah.mitchell@example.com", "phone_last4": "5582"})
    args = {"order_id": "A1008", "reason": "changed_mind", "action": "refund"}
    r1 = call_tool(session, "resolve_case", args)
    r2 = call_tool(session, "resolve_case", args)
    assert r1["action"] == "refund_pending_approval" and "NOT say the refund is done" in r1["message"]
    assert r2.get("already_resolved") is True


def test_bad_arguments_return_actionable_errors(session):
    r = call_tool(session, "verify_customer", {"email": "x@example.com", "phone_last4": "12"})
    assert not r["ok"] and "Invalid arguments" in r["error"] and "phone_last4" in r["error"]
    r = call_tool(session, "get_order", "{not json")
    assert not r["ok"] and "Invalid arguments" in r["error"]
    r = call_tool(session, "not_a_tool", {})
    assert not r["ok"] and "Unknown tool" in r["error"]


def test_allowed_list_restricts_tools(session):
    r = call_tool(session, "resolve_case", {}, allowed=["verify_customer", "get_order", "load_skill"])
    assert not r["ok"] and "load_skill" in r["error"] and "'returns'" in r["error"]
    r = call_tool(session, "resolve_case", {}, allowed=["verify_customer", "get_order"])  # raw loop: no skills
    assert not r["ok"] and "Unknown tool" in r["error"]
    r = call_tool(session, "made_up", {}, allowed=["verify_customer"])
    assert not r["ok"] and "Unknown tool" in r["error"]


def test_load_skill_activates_and_caps(session, monkeypatch):
    from support_agent.tools import available_tools, handlers
    r = call_tool(session, "load_skill", {"name": "returns"})
    assert r["ok"] and session.active_skills == ["returns"] and "resolve_case" in r["tools_now_available"]
    assert "resolve_case" in available_tools(session.active_skills)
    assert any(e["event"] == "skill_loaded" for e in session.tracer.events)
    assert not call_tool(session, "load_skill", {"name": "astrology"})["ok"]  # only registered skills
    monkeypatch.setattr(handlers, "MAX_ACTIVE", 1)
    session.active_skills[:] = ["returns", "other"]  # over the cap: oldest dropped on the next load
    call_tool(session, "load_skill", {"name": "returns"})
    assert session.active_skills == ["returns"]


def test_json_string_arguments_are_parsed(session):
    r = call_tool(session, "verify_customer", '{"email": "emily.carter@example.com", "phone_last4": "4471"}')
    assert r["ok"]


def test_tool_crash_becomes_message(session, monkeypatch):
    from support_agent.tools import registry
    spec = registry.TOOLS["get_order"]
    monkeypatch.setitem(registry.TOOLS, "get_order",
                        registry.ToolSpec(spec.name, spec.description, spec.args,
                                          lambda s, a: 1 / 0))
    r = call_tool(session, "get_order", {"order_id": "A1001"})
    assert not r["ok"] and "ZeroDivisionError" in r["error"]


def test_every_tool_call_is_traced(session):
    call_tool(session, "verify_customer", EMILY)
    events = [e for e in session.tracer.events if e["event"] == "tool_call"]
    assert events and {"name", "args", "result", "ok", "latency_ms"} <= events[-1].keys()


def test_openai_schemas_are_clean():
    schemas = {s["function"]["name"]: s["function"] for s in openai_schemas()}
    from support_agent.skills import SKILLS
    skill_tools = {t.name for s in SKILLS.values() for t in s.tools}
    assert set(schemas) == {"verify_customer", "get_order", "load_skill", "escalate", "open_case", "act"} | skill_tools
    params = schemas["resolve_case"]["parameters"]
    assert "title" not in params and params["properties"]["action"]["enum"] == ["refund", "exchange"]
    assert schemas["load_skill"]["parameters"]["properties"]["name"]["enum"] == list(SKILLS)


def _actions(session):
    from support_agent.store.database import connect
    with connect(session.db_path) as conn:
        return conn.execute("SELECT count(*) FROM actions WHERE run_id = ?", (session.run_id,)).fetchone()[0]


def test_p3_write_needs_a_later_turn(session):
    session.confirm_writes = True
    call_tool(session, "verify_customer", EMILY)
    args = {"order_id": "A1001", "reason": "defective", "action": "exchange", "note": "first wording"}
    session.turn = 1
    r = call_tool(session, "resolve_case", args)
    assert r["needs_confirmation"] and not r["ok"] and _actions(session) == 0
    assert "not a failure" in r["error"]
    again = call_tool(session, "resolve_case", args)  # same turn: still not, and says it's already prepared
    assert again.get("needs_confirmation") and "Already prepared" in again["error"]
    session.turn = 2  # the customer answered
    r = call_tool(session, "resolve_case", {**args, "note": "reworded note"})  # free text doesn't matter
    assert r["ok"] and r["action"] == "exchange" and _actions(session) == 1


def test_p3_different_args_are_a_new_proposal(session):
    session.confirm_writes = True
    call_tool(session, "verify_customer", EMILY)
    session.turn = 1
    call_tool(session, "resolve_case", {"order_id": "A1001", "reason": "defective", "action": "exchange"})
    session.turn = 2
    r = call_tool(session, "resolve_case", {"order_id": "A1001", "reason": "defective", "action": "refund"})
    assert r.get("needs_confirmation") and _actions(session) == 0


def test_p3_does_not_gate_escalation_or_reads(session):
    session.confirm_writes = True
    session.turn = 1
    assert call_tool(session, "escalate", {"topic": "phone", "summary": "Update phone number."})["ok"]
    assert call_tool(session, "verify_customer", EMILY)["ok"]
