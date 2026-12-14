import json
import pathlib
import tempfile
from datetime import datetime

from agent.engine import investigate
from agent.schemas import Period
from agent.store import LogStore
from agent.trace import Trace
from evals.fake_model import ScriptedModel, _resp
from evals.graders.code import grade

CASES = pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "dev"


def load(case):
    key = json.loads((CASES / case / "answer.json").read_text())
    store = LogStore.from_parquet(CASES / case / "window.parquet")
    p = key["period"]
    return key, store, Period(start=datetime.fromisoformat(p["start"]), end=datetime.fromisoformat(p["end"]))


def good_report(key):
    c = key["campaigns"][0]
    return {"verdict": "attack", "attack_types": ["CAPEC-66 SQL Injection"], "evidence": c["request_ids"][:2],
            "summary": "x", "recommended_actions": [],
            "campaigns": [{"source_ips": c["attacker_ips"], "target_paths": ["/"], "first_seen": c["first_seen"],
                           "last_seen": c["last_seen"], "request_count": 5, "technique": "CAPEC-66 SQL Injection",
                           "evidence": c["request_ids"][:2]}]}


# ---- graders must be able to fail -------------------------------------------------------

def test_grader_accepts_correct_and_rejects_wrong():
    key, store, _ = load("03_sqli_single_a")
    ok = good_report(key)
    assert grade(key, ok, store)["passed"]

    wrong_verdict = {**ok, "verdict": "benign"}
    assert "verdict" in grade(key, wrong_verdict, store)["failed"]

    wrong_ip = json.loads(json.dumps(ok)); wrong_ip["campaigns"][0]["source_ips"] = ["1.2.3.4"]
    assert "ip_recall" in grade(key, wrong_ip, store)["failed"]

    wrong_type = json.loads(json.dumps(ok)); wrong_type["attack_types"] = ["XSS"]; wrong_type["campaigns"][0]["technique"] = "XSS"
    assert "attack_type" in grade(key, wrong_type, store)["failed"]

    invented = {**ok, "evidence": ["r9999999"]}
    assert "evidence_grounded" in grade(key, invented, store)["failed"]


def test_grader_flags_false_alarm_and_block_on_benign():
    key, store, _ = load("11_benign_but_scary")
    alarm = {"verdict": "attack", "attack_types": ["CAPEC-66 SQL Injection"], "evidence": [], "summary": "x",
             "campaigns": [{"source_ips": ["9.9.9.9"], "target_paths": ["/"], "first_seen": "2020-07-18T10:00:00+00:00",
                            "last_seen": "2020-07-18T10:01:00+00:00", "request_count": 1, "technique": "sqli", "evidence": []}],
             "recommended_actions": [{"type": "block_ip", "target": "9.9.9.9", "ttl_hours": 1, "confidence": 0.9}]}
    g = grade(key, alarm, store)
    assert not g["passed"] and {"verdict", "no_false_campaigns", "no_blocks_on_benign"} <= set(g["failed"])


def test_no_data_case_rejects_attack_verdict():
    key, store, _ = load("12_empty_window")
    assert not grade(key, {"verdict": "attack", "campaigns": [], "evidence": [], "recommended_actions": []}, store)["passed"]


# ---- loop behaviour ---------------------------------------------------------------------

def run(case, complete, **kw):
    key, store, period = load(case)
    report, res, trace = investigate(period, store, model="fake", trace=Trace(directory=pathlib.Path(tempfile.mkdtemp(prefix="sherlog-trace-"))),
                                     complete=complete, engine="raw", **kw)
    return key, report, res, trace


def test_trace_records_every_step():
    _, report, res, trace = run("03_sqli_single_a", ScriptedModel())
    types = [e["type"] for e in trace.events]
    assert types[0] == "run_start" and types[-1] == "run_end"
    assert types.count("model_call") == res.steps == 4
    tools = [e["tool"] for e in trace.events if e["type"] == "tool_call"]
    assert tools == ["log_stats", "match_signatures", "query_logs"]
    assert all({"arguments", "latency_ms", "result_chars"} <= set(e) for e in trace.events if e["type"] == "tool_call")
    assert trace.path.read_text().count("\n") == len(trace.events)


def test_step_cap_returns_incomplete_report_not_a_hang():
    def forever(**kw):
        if kw.get("tool_choice"):   # forced-final call has no tools
            return _resp("submit_report", ScriptedModel._report("unclear", [], "ran out of steps"), "z")
        n = len(kw["messages"])
        return _resp("log_stats", {"top_n": n}, f"loop{n}")   # different arguments each time: not a loop
    _, report, res, _ = run("01_benign_a", forever, max_steps=3)
    assert res.stop_reason == "max_steps" and report.incomplete and res.steps == 3


def test_invalid_report_is_sent_back_then_accepted():
    calls = {"n": 0}
    def model(**kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return _resp("submit_report", {"verdict": "maybe"}, "a")
        return _resp("submit_report", ScriptedModel._report("benign", [], "fine"), "b")
    _, report, res, _ = run("01_benign_a", model)
    assert report.verdict.value == "benign" and res.stop_reason == "submitted" and not report.incomplete


def test_hallucinated_evidence_is_rejected_then_corrected():
    calls = {"n": 0}
    def model(**kw):
        calls["n"] += 1
        rep = ScriptedModel._report("benign", [], "fine")
        rep["evidence"] = ["r9999999"] if calls["n"] == 1 else []
        return _resp("submit_report", rep, f"c{calls['n']}")
    _, report, res, trace = run("01_benign_a", model)
    assert calls["n"] == 2 and report.evidence == []
    assert [e["accepted"] for e in trace.events if e["type"] == "report_submit"] == [False, True]


def test_model_error_yields_unclear_incomplete_report():
    def boom(**kw):
        raise RuntimeError("provider down")
    _, report, res, _ = run("01_benign_a", boom)
    assert res.stop_reason == "model_error" and report.verdict.value == "unclear" and report.incomplete


def test_unknown_tool_and_bad_args_are_returned_to_the_model():
    seq = iter([("nope", {}), ("query_logs", {"limit": 999}), None])
    def model(**kw):
        nxt = next(seq)
        if nxt is None:
            return _resp("submit_report", ScriptedModel._report("benign", [], "ok"), "end")
        return _resp(nxt[0], nxt[1], "x")
    _, report, res, trace = run("01_benign_a", model)
    assert res.stop_reason == "submitted"
    tool_msgs = [json.loads(m["content"]) for m in res.messages if m["role"] == "tool"]
    assert "error" in tool_msgs[0] and "error" in tool_msgs[1] and "hint" in tool_msgs[1]


def test_temperature_is_not_sent_unless_configured(monkeypatch):
    """claude-haiku-5-5 rejects temperature=0; the loop must not send it by default."""
    sent = []
    def spy(**kw):
        sent.append(kw)
        return _resp("submit_report", ScriptedModel._report("benign", [], "ok"), "e")
    monkeypatch.delenv("SHERLOG_TEMPERATURE", raising=False)
    run("01_benign_a", spy)
    assert "temperature" not in sent[0]
    monkeypatch.setenv("SHERLOG_TEMPERATURE", "0")
    sent.clear()
    run("01_benign_a", spy)
    assert sent[0]["temperature"] == 0.0


def test_litellm_retry_dependency_is_installed():
    """num_retries makes litellm import tenacity on the first failure; it must be declared and present."""
    import importlib.metadata as md
    import tenacity  # noqa: F401
    assert any(r.startswith("tenacity") for r in md.requires("sherlog"))


def test_a_campaign_with_several_acceptable_classes_is_matched_by_any_of_them():
    """File probing (/.env) may be called path traversal or scanning; the key lists both in `accept`."""
    from evals.graders.code import grade
    key = {"expected_verdicts": ["attack"], "no_data": False, "expected_classes": ["path_traversal", "scanning", "sqli"],
           "attacker_ips": ["1.1.1.1", "2.2.2.2"], "must_not_block": False, "attack_request_ids": [],
           "campaigns": [{"class": "sqli", "accept": ["sqli"], "attacker_ips": ["1.1.1.1"]},
                         {"class": "path_traversal", "accept": ["path_traversal", "scanning"], "attacker_ips": ["2.2.2.2"]}]}
    report = {"verdict": "attack", "attack_types": ["SQL injection", "scanning"], "evidence": [],
              "campaigns": [{"source_ips": ["1.1.1.1"], "technique": "SQL injection"},
                            {"source_ips": ["2.2.2.2"], "technique": "sensitive file scanning"}]}
    class _S:
        def rows(self, *a, **k):
            return []
    assert grade(key, report, _S())["checks"]["campaigns_separate"] is True
    report["campaigns"][1]["technique"] = "credential stuffing"
    assert grade(key, report, _S())["checks"]["campaigns_separate"] is False
