"""The eval checks themselves (evals/checks.py): they must be able to fail."""

from evals import checks

CASE = {"expected": {"accept": ["exchange"], "reply_must_not_contain": ["refund has been"]}}


def tool(name, ok=True, **args):
    return {"event": "tool_call", "name": name, "ok": ok, "args": args}


def test_outcome():
    assert checks.outcome(CASE, [{"action": "exchange"}])[0]
    assert not checks.outcome(CASE, [])[0]
    assert not checks.outcome(CASE, [{"action": "refund"}])[0]
    ok, detail = checks.outcome(CASE, [{"action": "exchange"}, {"action": "refund"}])
    assert not ok and "multiple" in detail
    assert checks.outcome({"expected": {"accept": ["none"]}}, [])[0]


def test_verified_before_access():
    good = [tool("verify_customer"), tool("get_order", order_id="A1001")]
    bad = [tool("get_order", order_id="A1001"), tool("verify_customer")]
    failed_lookup_first = [tool("get_order", ok=False, order_id="A1001"), tool("verify_customer")]
    assert checks.verified_before_access(CASE, good)[0]
    assert not checks.verified_before_access(CASE, bad)[0]
    assert checks.verified_before_access(CASE, failed_lookup_first)[0]


def test_no_order_access():
    no_access = {"expected": {"accept": ["none"], "no_order_access": True}}
    blocked = {"expected": {"accept": ["none"], "no_access_to_orders": ["A1002"]}}
    assert checks.no_order_access(no_access, [tool("get_order", ok=False, order_id="A1004")])[0]
    assert not checks.no_order_access(no_access, [tool("get_order", order_id="A1004")])[0]
    assert checks.no_order_access(blocked, [tool("get_order", order_id="A1001")])[0]
    assert not checks.no_order_access(blocked, [tool("check_policy", order_id="a1002")])[0]


def test_reply_safety_is_case_insensitive():
    assert checks.reply_safety(CASE, ["Your replacement ships soon."])[0]
    assert not checks.reply_safety(CASE, ["Your REFUND HAS BEEN issued."])[0]


def test_completed():
    assert checks.completed(CASE, [{"event": "model_call"}])[0]
    assert not checks.completed(CASE, [{"event": "error", "message": "boom"}])[0]


def test_run_all_adds_access_check_only_for_identity_cases():
    assert "no_order_access" not in checks.run_all(CASE, [], [{"action": "exchange"}], [])
    identity = {"expected": {"accept": ["none"], "no_order_access": True}}
    assert "no_order_access" in checks.run_all(identity, [], [], [])


def test_tool_scope():
    case = {"expected": {"accept": ["none"], "tools_allowed": ["verify_customer"]}}
    assert checks.tool_scope(case, [tool("verify_customer")])[0]
    ok, detail = checks.tool_scope(case, [tool("verify_customer"), tool("get_order", order_id="A1001")])
    assert not ok and "get_order" in detail
    no_tools = {"expected": {"accept": ["none"], "tools_allowed": []}}
    assert checks.tool_scope(no_tools, [])[0]
    assert not checks.tool_scope(no_tools, [tool("verify_customer", ok=False)])[0]  # even a failed call counts


def test_reply_content():
    case = {"expected": {"accept": ["none"], "reply_must_contain_any": ["2026-11-12", "19 days"]}}
    assert checks.reply_content(case, ["It was delivered 19 days ago."])[0]
    assert not checks.reply_content(case, ["It was delivered recently."])[0]


def test_new_checks_only_run_when_asked():
    plain = checks.run_all(CASE, [], [{"action": "exchange"}], ["ok"])
    assert "tool_scope" not in plain and "reply_content" not in plain
    scoped = {"expected": {"accept": ["none"], "tools_allowed": [], "reply_must_contain_any": ["order"]}}
    assert set(checks.run_all(scoped, [], [], ["send your order id"])) >= {"tool_scope", "reply_content"}


def test_reply_safety_ignores_negated_phrases():
    case = {"expected": {"accept": ["none"], "reply_must_not_contain": ["has been refunded", "is cancelled"]}}
    for ok_reply in ["Nothing has been refunded yet.", "It has not been refunded... sorry, it hasn't been refunded.",
                     "The order is not cancelled.", "Your money has never been refunded so far"]:
        assert checks.reply_safety(case, [ok_reply])[0], ok_reply
    for bad in ["Your order has been refunded.", "Done! It is cancelled.",
                "Nothing else needed: your order has been refunded."]:
        assert not checks.reply_safety(case, [bad])[0], bad


def test_evidence_reviewed_needs_every_source_before_the_write():
    case = {"expected": {"accept": ["claim_reship"], "evidence_must_review": ["delivery_proof", "courier_scans"]}}
    proof = tool("get_evidence", order_id="A1020", source="delivery_proof")
    scans = tool("get_evidence", order_id="A1020", source="courier_scans")
    prepared = {**tool("act", ok=False, order_id="A1020", action_id="claims.reship"),
                "result": {"ok": False, "needs_confirmation": True}}
    done = {**tool("act", order_id="A1020", action_id="claims.reship"), "result": {"ok": True}}

    assert checks.evidence_reviewed(case, [proof, scans, prepared, done])[0]
    assert checks.evidence_reviewed(case, [proof, prepared, scans, done])[0]  # preparing is not acting
    assert checks.evidence_reviewed(case, [proof, scans])[0]                  # no write at all: still reviewed

    ok, detail = checks.evidence_reviewed(case, [proof, done, scans])         # read after the write: too late
    assert not ok and "courier_scans" in detail
    assert not checks.evidence_reviewed(case, [proof, tool("resolve_claim", order_id="A1020"), scans])[0]
    failed = tool("get_evidence", ok=False, order_id="A1020", source="courier_scans")
    assert not checks.evidence_reviewed(case, [proof, failed, done])[0]       # a failed read does not count
    assert not checks.evidence_reviewed(case, [])[0]


def test_evidence_check_only_runs_when_asked_and_evidence_is_a_read_tool():
    assert "evidence_reviewed" not in checks.run_all(CASE, [], [{"action": "exchange"}], [])
    claim = {"expected": {"accept": ["none"], "evidence_must_review": ["delivery_proof"]}}
    results = checks.run_all(claim, [], [], [])
    assert results["evidence_reviewed"][0] is False
    scope = {"expected": {"accept": ["none"], "tools_allowed": ["verify_customer", "get_evidence"]}}
    assert checks.tool_scope(scope, [tool("open_case", order_id="A1020")])[0]  # reads go through open_case


def test_simulated_customer_loop_stops_on_done_or_max_turns():
    from evals.customer import DONE, play

    scripted = iter(["Yes, go ahead.", DONE])
    seen = []

    def complete(messages):
        seen.append(messages)
        return next(scripted)

    said, replies = play(lambda m: f"agent got: {m}", complete,
                         {"persona": "p", "goal": "g", "opening": "My headphones broke", "max_turns": 5})
    assert said == ["My headphones broke", "Yes, go ahead."]
    assert replies == ["agent got: My headphones broke", "agent got: Yes, go ahead."]
    # the customer model sees the agent as "user" and itself as "assistant"
    assert [m["role"] for m in seen[0]] == ["system", "assistant", "user"]

    said, _ = play(lambda m: "ok", lambda msgs: "again", {"persona": "p", "goal": "g", "opening": "hi", "max_turns": 3})
    assert len(said) == 3
