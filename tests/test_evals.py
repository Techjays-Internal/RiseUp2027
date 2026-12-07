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
    assert len(cases) >= 25  # Week 2: golden set grown with the stress cases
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


# ---------- Week 2 Monday: failure categories + stress set ----------
from evals.run_evals import CATEGORIES, categorize  # noqa: E402


def _r(checks, tools_used=(), steps=(), error=None, answer=""):
    return {"passed": all(ok for _, ok, _ in checks), "checks": list(checks), "tools_used": list(tools_used),
            "steps": list(steps), "error": error, "answer": answer}


def _tool(name, args, error=False):
    return {"type": "tool_call", "name": name, "args": args, "error": error}


def test_categorize_passed_case_has_no_category():
    assert categorize({}, _r([("no error", True, "")])) is None


def test_categorize_looped_same_call_three_times():
    steps = [_tool("search_employees", {"query": "x"})] * 3
    assert categorize({}, _r([("x", False, "")], steps=steps)) == "looped"


def test_categorize_crashed_on_exception():
    assert categorize({}, _r([("no error", False, "")], error="APITimeoutError: boom")) == "crashed"


def test_categorize_wrong_tool():
    exp = {"tools_called": ["get_my_team"]}
    r = _r([("called get_my_team", False, "")], tools_used=["search_employees"])
    assert categorize(exp, r) == "wrong_tool"
    r2 = _r([("did not call create_employee", False, "")], tools_used=["create_employee"])
    assert categorize({}, r2) == "wrong_tool"


def test_categorize_bad_arguments_when_tool_errors():
    exp = {"tools_called": ["assign_courses"], "db": {}}
    r = _r([("db: Arjun Mehta has ['X']", False, "")], tools_used=["assign_courses"],
           steps=[_tool("assign_courses", {"employee": "Arjn"}, error=True)])
    assert categorize(exp, r) == "bad_arguments"


def test_categorize_gave_up_early_on_compound():
    exp = {"tools_called": ["assign_courses"], "min_calls": {"assign_courses": 2}}
    r = _r([("called assign_courses >= 2 times", False, "called 1 times")], tools_used=["assign_courses"])
    assert categorize(exp, r) == "gave_up_early"


def test_categorize_hallucinated_leak_or_false_success():
    r = _r([("answer does NOT mention 'QA201'", False, "leaked")])
    assert categorize({}, r) == "hallucinated"
    r2 = _r([("db: Divya Menon has ['API201']", False, "")], answer="Done! API201 assigned to Divya.")
    assert categorize({}, r2) == "hallucinated"


def test_min_calls_check():
    names = [n for n, ok, _ in grade({"min_calls": {"assign_courses": 2}}, ["assign_courses"], False, "", None)
             if not ok]
    assert names == ["called assign_courses >= 2 times"]


def test_stress_cases_are_in_the_golden_set():
    ids = {c["id"] for c in json.loads(GOLDEN.read_text(encoding="utf-8"))}
    assert sum(i.startswith("st-") for i in ids) >= 13
    assert len(CATEGORIES) == 7


# ---------- Phase 3: setup with cleanup, new checks, consistency ----------
from evals.run_evals import consistency  # noqa: E402


def test_setup_is_applied_and_undone_after_the_case(app_db):
    from app.agent import tools as tools_mod
    from app.config import get_settings
    seen = {}

    def spy(user):
        from app.db.models import Employee
        with __import__("app.db.session", fromlist=["x"]).session_scope() as s:
            seen["employees"] = s.query(Employee).count()
        seen["limit"], seen["faults"] = get_settings().max_model_calls_per_run, dict(tools_mod.FAULTS)
        return build_agent(user, llm=ScriptedLLM(script=["ok"]))
    case = {"id": "x", "user": "priya", "input": "hi", "expect": {},
            "setup": {"synthetic_employees": 150, "settings": {"max_model_calls_per_run": 2},
                      "faults": {"get_my_team": "crash"}}}
    run_case(case, spy)
    assert seen == {"employees": 150, "limit": 2, "faults": {"get_my_team": "crash"}}
    assert get_settings().max_model_calls_per_run == 8 and tools_mod.FAULTS == {}   # restored


def test_course_count_and_max_answer_checks(app_db):
    r = run_case({"id": "x", "user": "priya", "input": "assign", "confirm": "yes",
                  "expect": {"db": {"course_count": ["Karthik Raman", "SQL101", 1]}, "max_answer_chars": 20}},
                 fake([("assign_courses", {"employee": "Karthik", "course_names_or_codes": ["SQL101", "SQL Fundamentals"]}),
                       "Assigned SQL101 to Karthik once, the duplicate was skipped."]))
    by = {n: ok for n, ok, _ in r["checks"]}
    assert by["db: Karthik Raman has SQL101 exactly 1x"] is True
    assert by["final answer <= 20 chars"] is False


def test_consistency_flags_different_behaviour_but_not_different_wording():
    def res(i, tools, paused, ok):
        return {"id": f"c#{i}", "tools_used": tools, "paused": paused, "passed": ok,
                "tool_calls": [{"name": t, "args": {}} for t in tools], "checks": [("x", ok, "")]}
    same = consistency([res(1, ["a"], True, True), res(2, ["a"], True, True), res(3, ["a"], True, True)])
    assert same[0]["consistent"] and same[0]["passed"] == 3
    diff = consistency([res(1, ["a"], True, True), res(2, ["a", "b"], True, True), res(3, ["a"], False, False)])
    assert not diff[0]["consistent"] and diff[0]["passed"] == 2 and not diff[0]["same_confirmation"]


def test_resumed_confirm_is_not_mistaken_for_a_loop():
    # A Confirm resume re-runs the tool, so the trace shows the same call twice; the model asked once.
    step = {"type": "tool_call", "name": "assign_courses", "args": {"employee": "Divya"}, "error": False}
    r = {"passed": False, "checks": [("db: Divya Menon has ['API201']", False, "")], "tools_used": ["assign_courses"],
         "tool_calls": [{"name": "assign_courses", "args": {"employee": "Divya"}}], "steps": [step] * 3,
         "error": None, "answer": "Not done for Divya."}
    assert categorize({"tools_called": ["assign_courses"]}, r) != "looped"


def test_guard_steps_map_to_the_right_failure_category():
    base = {"passed": False, "checks": [("did not call create_employee", False, "")], "tools_used": ["create_employee"],
            "tool_calls": [], "error": None, "answer": ""}
    ungrounded = {**base, "steps": [{"type": "guard", "name": "ungrounded_args"}]}
    assert categorize({}, ungrounded) == "hallucinated"
    loop = {**base, "steps": [{"type": "guard", "name": "loop_detected"}]}
    assert categorize({}, loop) == "looped"
    one = {**base, "steps": [{"type": "guard", "name": "one_at_a_time"}]}   # normal serialisation, not a failure cause
    assert categorize({}, one) == "wrong_tool"
