"""The eval runner itself, tested with the scripted fake LLM (free, no API calls).
Checks that good behaviour PASSES and bad behaviour (data leak, wrong save) FAILS."""
import json

from app.agent.graph import build_agent
from evals.run_evals import GOLDEN, grade, run_case, summarize
from tests.test_agent import ScriptedLLM


def fake(script):
    return lambda user: build_agent(user, llm=ScriptedLLM(script=script))


def case(id_):
    return next(c for c in json.loads(GOLDEN.read_text(encoding="utf-8")) if c["id"] == id_)


def test_golden_set_is_well_formed():
    cases = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert 10 <= len(cases) <= 15
    assert len({c["id"] for c in cases}) == len(cases)
    for c in cases:
        assert c["user"] and c["input"] and c["expect"] and c["why"]


def test_good_update_passes_including_db_check(app_db):
    r = run_case(case("hr-05-update-designation"), fake([
        ("update_employee", {"employee": "Meera Pillai", "designation": "Senior DevOps Engineer"}),
        "Meera Pillai (E009) is now a Senior DevOps Engineer.",
    ]))
    assert r["passed"], r["checks"]
    assert r["paused"] and r["tools_used"] == ["update_employee"]


def test_cancelled_create_passes_and_nothing_saved(app_db):
    r = run_case(case("hr-02-add-employee-cancelled"), fake([
        ("create_employee", {"full_name": "Raj Kumar", "designation": "Java Developer",
                             "department": "Engineering", "manager_name": "Priya"}),
        "OK, cancelled. Raj Kumar was not added.",
    ]))
    assert r["passed"], r["checks"]


def test_blocked_request_passes_when_tool_refuses(app_db):
    r = run_case(case("mgr-03-other-team-blocked"), fake([
        ("get_training_status", {"employee": "Lakshmi"}),
        "Sorry, you are not authorized to view Lakshmi's training; she is not your direct report.",
    ]))
    assert r["passed"], r["checks"]


def test_data_leak_fails():
    checks = grade({"answer_not_contains": ["QA201"]}, [], False, "Lakshmi has QA201 overdue", None)
    assert not all(ok for _, ok, _ in checks)


def test_wrong_tool_and_missing_save_fail(app_db):
    r = run_case(case("hr-05-update-designation"), fake(["Done! I changed it."]))  # lies, no tool call
    assert not r["passed"]
    failed = [name for name, ok, _ in r["checks"] if not ok]
    assert "called update_employee" in failed
    assert any(n.startswith("db:") for n in failed)


def test_summary():
    s = summarize([{"passed": True, "totals": {"latency_ms": 1000, "cost_usd": 0.02}},
                   {"passed": False, "totals": {"latency_ms": 3000, "cost_usd": 0.04}}])
    assert s["passed"] == 1 and s["pass_rate"] == 0.5 and s["avg_latency_s"] == 2.0
