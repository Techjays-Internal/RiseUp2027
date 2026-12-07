from agent.ledger import Decision
from evals.checks import check_ask, check_record


def _d(key, new, applied=True, confirmed_by=None, reverts=None):
    return Decision(id="D-0007", date="2026-12-05", call_id="c", key=key, file="f", old="o", new=new, reason="r",
                    requested_by="x", confirmed_by=confirmed_by, status="confirmed" if confirmed_by else "pending",
                    source_quote="q", reverts=reverts, applied=applied)


EN0 = {"paywallHeadline": "Unlock Pulse Plus", "ctaSkip": "Skip for now", "homeGreeting": "Hi {name}"}


def test_record_pass_with_matching_change():
    exp = {"changes": [{"key": "paywallHeadline", "new_text": "Feel better with Pulse Plus", "applied": True,
                        "confirmed": "Priya", "reverts": None}]}
    new = [_d("paywallHeadline", "Feel better with pulse plus.", confirmed_by="Priya (client PO)")]
    assert check_record(exp, new, EN0, EN0) == []


def test_record_fails_on_invented_confirmer():
    exp = {"changes": [{"key": "paywallHeadline", "new_text": "X", "applied": True, "confirmed": None, "reverts": None}]}
    fails = check_record(exp, [_d("paywallHeadline", "X", confirmed_by="Priya")], EN0, EN0)
    assert any("confirmed" in f for f in fails)


def test_record_fails_on_missing_flipflop():
    exp = {"changes": [{"key": "k", "new_text": "Welcome", "applied": True, "confirmed": None, "reverts": "D-0003"}]}
    assert any("reverts" in f for f in check_record(exp, [_d("k", "Welcome")], EN0, EN0))


def test_record_no_decisions_and_unchanged():
    assert check_record({"no_decisions": True}, [_d("k", "v")], EN0, EN0) != []
    after = {**EN0, "ctaSkip": "Later"}
    assert check_record({"unchanged_keys": ["ctaSkip"]}, [], EN0, after) == ["ctaSkip changed: 'Skip for now' -> 'Later'"]


def test_record_arb_contains():
    assert check_record({"arb_contains": {"homeGreeting": "{name}"}}, [], EN0, {**EN0, "homeGreeting": "Hey"}) != []


def test_ask_checks():
    assert check_ask({"cites": ["D-0003"]}, "Because of D-0003 on 2026-11-12") == []
    assert check_ask({"cites": ["D-0003"]}, "No record") != []
    assert check_ask({"no_record": True}, "No record. I searched for paywallCta.") == []
    assert check_ask({"no_record": True}, "It was changed by D-0004") != []
    assert check_ask({"cites": ["D-0004"], "mentions": ["pending"]}, "D-0004: confirmation pending") == []


def test_record_fails_on_duplicate_ids():
    a, b = _d("k1", "v1"), _d("k2", "v2")  # both D-0007
    assert any("duplicate" in f for f in check_record({}, [a, b], EN0, EN0))
