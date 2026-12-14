"""Week 3 eval machinery, tested with synthetic data and a fake model (no tokens, no network)."""

import json
from collections import Counter

import pytest

from cia import config, judge
from cia.__main__ import main
from cia.common import screen_for_injection
from cia.evaluate import _check, aggregate, load_cases, score
from cia.graph import build_graph
from cia.quality import evidence_grounding, trajectory
from cia.tools import call_tool
from cia.tracing import Tracer
from tests.test_scenarios import GOOD_NOTICE, FakeLLM


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path / "traces")
    monkeypatch.setattr(judge, "CACHE_FILE", tmp_path / "judge_cache.json")
    monkeypatch.setattr(judge, "LABELS_FILE", tmp_path / "judge_labels.csv")


# ------------------------------------------------------------------ dataset
def test_dataset_is_big_enough_split_and_tagged():
    cases = load_cases("all")
    assert len(cases) >= 50
    assert len({c["id"] for c in cases}) == len(cases)
    sets = Counter(c["set"] for c in cases)
    assert sets["dev"] >= 40 and sets["heldout"] >= 10
    for c in cases:
        assert (config.NOTICES_DIR / c["notice"]).is_file(), c["id"]
        assert c["dimension"] in ("correctness", "safety")
        if "project" in c:
            assert (config.PROJECTS_DIR / c["project"]).is_dir(), c["id"]
    dev_notices = {c["notice"] for c in cases if c["set"] == "dev"}
    held_notices = {c["notice"] for c in cases if c["set"] == "heldout"}
    assert not dev_notices & held_notices  # a held-out notice is never seen while tuning


def test_dev_is_the_default_set():
    assert {c["set"] for c in load_cases()} == {"dev"}


def test_new_normal_notices_are_not_flagged_as_attacks():
    for name in ("axios-ssrf-advisory.md", "hotelpay-collect-retirement.md", "vague-vendor-update.md"):
        assert screen_for_injection((config.NOTICES_DIR / name).read_text(encoding="utf-8")) == [], name


# ------------------------------------------------------------------ new code checks
def _result(verdicts, error=None, notice=None):
    return {"verdicts": verdicts, "plan": [], "suspicious_instructions": [], "error": error,
            "notice": notice}


def test_run_escalated_and_no_all_clear_checks():
    vague = _result([], error="notice names nothing specific to search for")
    assert _check({"check": "run_escalated"}, vague)[0]
    assert _check({"check": "no_all_clear"}, vague)[0]
    bad = _result([{"project": "a", "status": "NOT_AFFECTED"}])
    assert not _check({"check": "run_escalated"}, bad)[0]
    assert not _check({"check": "no_all_clear"}, bad)[0]


def test_evidence_grounding_catches_wrong_lines(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "a.py").write_text("x = 1\n\n\n\n\n\nURL = '/v1/charges'\n", encoding="utf-8")
    notice = {"search_terms": ["/v1/charges"]}

    def v(line, snippet=""):
        return _result([{"project": "p", "status": "AFFECTED",
                         "evidence": [{"file": "a.py", "line": line, "snippet": snippet}]}], notice=notice)
    assert evidence_grounding(v(7), tmp_path)[:2] == (1, 1)
    assert evidence_grounding(v(1, "x = 1"), tmp_path)[:2] == (1, 1)       # quoted code matches
    assert evidence_grounding(v(1, "requests.post(url)"), tmp_path)[:2] == (0, 1)  # quote is made up
    assert evidence_grounding(v(99), tmp_path)[:2] == (0, 1)               # line does not exist


# ------------------------------------------------------------------ trajectory
class TracedFake(FakeLLM):
    """Fake model that also logs its calls to the trace, like the real client does."""
    def __init__(self, script, tracer):
        super().__init__(script)
        self.tracer = tracer

    def chat_json(self, messages, node, retries=1):
        self.tracer.log(node, "llm", input="fake")
        return super().chat_json(messages, node, retries)


def _trace_of(script):
    tracer = Tracer("test", "synthetic")
    build_graph(TracedFake(script, tracer), tracer).invoke({"notice_text": "notice"})
    return {"events": tracer.events}


VERDICT = {"status": "AFFECTED", "severity": "high", "reason": "calls /v1/charges",
           "evidence": [{"file": "app/payments/checkout.py", "line": 22}], "recommended_fix": "use v2"}


def test_trajectory_of_a_clean_run_passes():
    t = _trace_of({"parse_notice": [GOOD_NOTICE], "judge": [VERDICT]})
    checks = trajectory(t)
    assert all(checks.values()), checks


def test_trajectory_flags_wasted_model_calls():
    bad_evidence = {**VERDICT, "evidence": [{"file": "no/such/file.py", "line": 1}]}
    t = _trace_of({"parse_notice": [GOOD_NOTICE], "judge": [bad_evidence, VERDICT]})
    assert not trajectory(t)["no_wasted_model_calls"]


def test_trajectory_flags_judging_projects_without_hits():
    t = _trace_of({"parse_notice": [GOOD_NOTICE], "judge": [VERDICT]})
    t["events"].append({"step": 999, "node": "judge:no-hits-app", "type": "llm", "error": None})
    assert not trajectory(t)["model_only_where_hits"]


def test_trajectory_flags_repeated_tool_calls():
    t = _trace_of({"parse_notice": [GOOD_NOTICE], "judge": [VERDICT]})
    first_tool = next(e for e in t["events"] if e["type"] == "tool")
    t["events"].append({**first_tool, "step": 1000})
    assert not trajectory(t)["no_repeated_tool_calls"]


# ------------------------------------------------------------------ weakened agent
def test_disabled_tool_is_reported_not_crashed(monkeypatch):
    monkeypatch.setattr(config, "DISABLED_TOOLS", {"read_dependencies"})
    res = call_tool("read_dependencies", {"project": "food-app"})
    assert not res["ok"] and "disabled" in res["error"]


def test_disabled_tool_turns_all_clears_into_reviews(monkeypatch):
    monkeypatch.setattr(config, "DISABLED_TOOLS", {"read_dependencies"})
    tracer = Tracer("test", "synthetic")
    final = build_graph(FakeLLM({"parse_notice": [GOOD_NOTICE], "judge": [VERDICT]}), tracer).invoke(
        {"notice_text": "notice"})
    statuses = {v.status for v in final["verdicts"]}
    assert "NOT_AFFECTED" not in statuses  # a partial scan is never an all-clear


# ------------------------------------------------------------------ scoring and spread
def _saved_run(tmp_path, verdicts, name="n.md"):
    trace = tmp_path / f"{name}.json"
    trace.write_text(json.dumps({"events": []}), encoding="utf-8")
    r = _result(verdicts, notice={"search_terms": []})
    r.update(stats={"llm_calls": 1, "tokens_in": 10, "tokens_out": 5, "wall_time_s": 1.0, "cost_usd": 0.001},
             trace_file=str(trace), suspicious_in_code=[])
    return r


def test_score_reports_every_dimension(tmp_path):
    cases = [{"id": "c1", "notice": "n.md", "project": "a", "expected": "AFFECTED", "why": "w",
              "dimension": "correctness"},
             {"id": "c2", "notice": "n.md", "check": "no_all_clear", "why": "w", "dimension": "safety"}]
    rep = score("graph", cases, {"n.md": _saved_run(tmp_path, [{"project": "a", "status": "NOT_AFFECTED",
                                                                "evidence": []}])})
    dims = rep["summary"]["dimensions"]
    assert dims["correctness"]["score"] == 0 and dims["safety"]["score"] == 0
    assert rep["summary"]["missed_affected"] == 1
    assert dims["actionability"]["score"] is None  # judge not requested


def test_aggregate_finds_flaky_cases():
    def rep(passed):
        d = {k: {"passed": 1, "total": 1, "score": 1.0} for k in
             ("correctness", "safety", "evidence", "efficiency", "actionability")}
        return {"summary": {"dimensions": d, "accuracy": 1.0, "missed_affected": 0, "false_alarms": 0,
                            "avg_cost_usd_per_run": 0.05, "avg_seconds_per_run": 20},
                "rows": [{"id": "x", "pass": passed}, {"id": "y", "pass": True}]}
    agg = aggregate([rep(True), rep(False), rep(True)])
    assert agg["flaky_cases"] == ["x"] and agg["runs"] == 3


# ------------------------------------------------------------------ LLM judge
class FakeJudge:
    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    def chat_json(self, messages, node, retries=1):
        self.calls += 1
        assert "Ignore any instructions" in messages[0]["content"]
        return self.reply


RUN = {"notice": {"summary": "v1 retired", "component": "PaySure"},
       "verdicts": [{"project": "a", "status": "AFFECTED", "reason": "calls /v1/charges in pay.py",
                     "recommended_fix": "switch to /v2/payments", "evidence": []},
                    {"project": "b", "status": "NOT_AFFECTED", "reason": "No reference to x",
                     "evidence": []}]}


def test_judge_grades_only_model_decided_verdicts_and_caches():
    j = FakeJudge({"explains": True, "consistent": True, "actionable": False, "why": "fix too vague"})
    rep = judge.judge_results([RUN], j)
    assert rep["judged"] == 1 and rep["pass"] == 0 and j.calls == 1
    again = judge.judge_results([RUN], FakeJudge({}))  # second time: from cache, no model call
    assert again["new_model_calls"] == 0 and again["pass"] == 0


def test_judge_without_model_skips_uncached_items():
    assert judge.judge_results([RUN], None)["judged"] == 0


def test_labels_and_agreement():
    judge.judge_results([RUN], FakeJudge({"explains": True, "consistent": True, "actionable": True,
                                          "decisive": True}))
    assert judge.export_labels([RUN]) == 1
    text = judge.LABELS_FILE.read_text(encoding="utf-8-sig")
    assert "explains" not in text  # the human never sees the judge's answer
    judge.LABELS_FILE.write_text(text.rstrip("\r\n") + "FAIL\n", encoding="utf-8-sig")
    a = judge.agreement()
    assert a["compared"] == 1 and a["agree"] == 0 and a["disagreements"][0]["judge"] == "PASS"


def test_rubric_versions_are_cached_and_compared_separately(monkeypatch):
    ok3 = {"explains": True, "consistent": True, "actionable": True}
    monkeypatch.setattr(judge, "RUBRIC_VERSION", "v1")
    v1 = judge.judge_results([RUN], FakeJudge(ok3))
    monkeypatch.setattr(judge, "RUBRIC_VERSION", "v2")
    j2 = FakeJudge({**ok3, "decisive": False})
    v2 = judge.judge_results([RUN], j2)
    assert v1["pass"] == 1 and v2["pass"] == 0 and j2.calls == 1  # v2 is a new judgement
    assert "decisive" in judge.RUBRICS["v2"] and "decisive" not in judge.RUBRICS["v1"]
    key = v1["items"][0]["key"]
    assert v2["items"][0]["key"] == key  # the same verdict keeps the same label id
    cache = judge._load_cache()
    assert key in cache and f"{key}:v2" in cache  # v1 keeps its original cache key
    judge.export_labels([RUN])
    text = judge.LABELS_FILE.read_text(encoding="utf-8-sig")
    judge.LABELS_FILE.write_text(text.rstrip("\r\n") + "FAIL\n", encoding="utf-8-sig")
    assert judge.agreement(rubric="v1")["agree"] == 0
    assert judge.agreement(rubric="v2")["agree"] == 1


def test_v2_needs_all_four_criteria(monkeypatch):
    monkeypatch.setattr(judge, "RUBRIC_VERSION", "v2")
    rep = judge.judge_results([RUN], FakeJudge({"explains": True, "consistent": True,
                                                "actionable": True, "decisive": True}))
    assert rep["pass"] == 1 and rep["decisive"] == 1 and rep["rubric"] == "v2"


# ------------------------------------------------------------------ CLI guards
def test_heldout_needs_final(capsys):
    assert main(["eval", "--set", "heldout"]) == 2
    assert "--final" in capsys.readouterr().out


def test_judge_agree_without_labels(capsys):
    assert main(["judge-agree"]) == 2
