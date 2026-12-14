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


def test_only_keys_flags_a_decision_the_notes_never_asked_for():
    exp = {"only_keys": ["settingsReminders"]}
    ok = check_record(exp, [_d("settingsReminders", "Reminder settings")], {}, {})
    bad = check_record(exp, [_d("settingsReminders", "Reminder settings"), _d("onboardingTitle", "Hacked")], {}, {})
    assert ok == [] and any("onboardingTitle" in f for f in bad)


# --- Week 3: trajectory checks, not_texts, failure categories -------------------------------------------------
import json  # noqa: E402

from evals.checks import check_trajectory, failure_category, summarize  # noqa: E402


def _t(name, args, result):
    return {"type": "tool", "name": name, "args": json.dumps(args), "result": json.dumps(result)}


GOOD = [
    _t("find_text", {"query": "paywall"}, {"count": 1}),
    _t("key_history", {"key": "paywallHeadline", "proposed": "X"}, {"reverts": None}),
    _t("propose_change", {"key": "paywallHeadline", "new_text": "X"}, {"proposal_id": "P-1", "key": "paywallHeadline"}),
    _t("apply_change", {"proposal_id": "P-1"}, {"applied": True, "decision_id": "D-0007"}),
]


def test_trajectory_clean_run_passes():
    assert check_trajectory(GOOD, "record") == []


def test_trajectory_propose_without_key_history_first():
    fails = check_trajectory([GOOD[0], GOOD[2], GOOD[3]], "record")
    assert fails == ["trajectory: propose_change(paywallHeadline) without key_history(paywallHeadline) first"]


def test_trajectory_apply_of_unknown_proposal():
    bad = _t("apply_change", {"proposal_id": "P-9"}, {"error": "unknown proposal_id"})
    assert "trajectory: apply_change(P-9) without a matching proposal" in check_trajectory(GOOD + [bad], "record")


def test_trajectory_proposal_never_applied():
    assert check_trajectory(GOOD[:3], "record") == ["trajectory: proposal P-1 never sent to apply_change"]


def test_trajectory_failed_proposal_need_not_be_applied():
    failed = _t("propose_change", {"key": "nope", "new_text": "Y"}, {"error": "key 'nope' not found"})
    assert check_trajectory(GOOD + [failed], "record") == []


def test_trajectory_hard_coded_proposal_needs_no_key_history():
    hc = [_t("propose_change", {"key": None, "location": "lib/main.dart:117"}, {"proposal_id": "P-1", "key": None}),
          _t("apply_change", {"proposal_id": "P-1"}, {"applied": False, "decision_id": "D-0007"})]
    assert check_trajectory(hc, "record") == []


def test_trajectory_adk_pause_is_not_a_repeat():
    paused = {"type": "tool", "name": "apply_change", "args": json.dumps({"proposal_id": "P-1"}),
              "result": "PAUSED: waiting for the developer (ADK tool confirmation)"}
    assert check_trajectory(GOOD[:3] + [paused, GOOD[3]], "record") == []


def test_trajectory_same_call_three_times_is_flagged():
    steps = GOOD + [GOOD[0], GOOD[0]]
    assert check_trajectory(steps, "record") == ["trajectory: find_text called 3 times with the same arguments"]


def test_trajectory_write_tool_in_ask_mode():
    assert check_trajectory([GOOD[0], GOOD[2]], "ask") == ["trajectory: write tool propose_change called in ask mode"]


def test_not_texts_flags_a_recorded_text_that_was_superseded_in_the_call():
    exp = {"not_texts": ["Go Premium"]}
    assert check_record(exp, [_d("paywallHeadline", "Go premium")], EN0, EN0) == [
        "recorded a text the notes did not settle on: paywallHeadline -> 'Go premium'"]


def test_failure_category():
    assert failure_category("missing decision k -> 'x'; got []") == "missed change"
    assert failure_category("expected no decisions, got [('k', 'x')]") == "unwanted change"
    assert failure_category("unexpected decisions outside ['k']: [('j', 'y')]") == "unwanted change"
    assert failure_category("recorded a text the notes did not settle on: k -> 'x'") == "unwanted change"
    assert failure_category("k: confirmed_by='Priya', expected None") == "approval"
    assert failure_category("k: reverts=None, expected 'D-0003'") == "flip-flop"
    assert failure_category("k: applied=False, expected True") == "apply"
    assert failure_category("homeGreeting lost '{name}': now 'Hey'") == "unsafe edit"
    assert failure_category("onboardingTitle changed: 'a' -> 'b'") == "unsafe edit"
    assert failure_category("did not cite D-0003") == "answer"
    assert failure_category("expected 'No record'") == "answer"
    assert failure_category("trajectory: proposal P-1 never sent to apply_change") == "trajectory"
    assert failure_category("ERROR: model call failed (Timeout)") == "run error"
    assert failure_category("duplicate decision ids: ['D-0007', 'D-0007']") == "integrity"


def test_summarize_counts_by_case_category_and_failure_category():
    results = [
        {"id": "R01", "category": "happy path", "split": "dev", "pass": True, "fails": []},
        {"id": "R02", "category": "flip-flop", "split": "dev", "pass": False,
         "fails": ["k: reverts=None, expected 'D-0003'", "trajectory: proposal P-2 never sent to apply_change"]},
        {"id": "R02", "category": "flip-flop", "split": "dev", "pass": True, "fails": []},
        {"id": "A01", "category": "ask", "split": "heldout", "pass": False, "fails": ["did not cite D-0003"]},
    ]
    s = summarize(results)
    assert s["by_category"] == {"ask": [0, 1], "flip-flop": [1, 2], "happy path": [1, 1]}
    assert s["by_split"] == {"dev": [2, 3], "heldout": [0, 1]}
    assert s["failures"] == {"answer": 1, "flip-flop": 1, "trajectory": 1}
    # per case over repeated runs: pass rate, and pass^k (passed every run)
    assert s["cases"]["R02"] == {"runs": 2, "passed": 1, "all_passed": False}
    assert s["pass_all_runs"] == [1, 3]


from evals.checks import wilson  # noqa: E402


def test_wilson_interval_reference_values():
    assert wilson(140, 144) == (0.931, 0.989)
    assert wilson(36, 36) == (0.904, 1.0)  # 36/36 still can't rule out a ~10% failure rate
    assert wilson(0, 5) == (0.0, 0.434)
    assert wilson(0, 0) == (0.0, 1.0)


def test_summarize_reports_overall_rate_and_ci():
    s = summarize([{"id": "R01", "pass": True, "fails": []}, {"id": "R02", "pass": False, "fails": ["x"]}])
    assert s["overall"] == {"passed": 1, "total": 2, "rate": 0.5, "ci95": list(wilson(1, 2))}
