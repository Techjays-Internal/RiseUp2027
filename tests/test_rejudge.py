import json
from types import SimpleNamespace

from support_resolver.config import Settings
from support_resolver.evals.judge import CRITERIA, RUBRIC_VERSION
from support_resolver.evals.rejudge import rejudge_run
from tests.test_labels import _make_run_dir

SETTINGS = Settings(base_url="http://x/v1", api_key="k", model="m")


def _summary(run_dir, cases):
    (run_dir / "summary.json").write_text(json.dumps({"rubric_version": "v1", "cases": cases}))


def _judge(passes):
    return lambda text, settings: SimpleNamespace(
        verdicts={c: {"pass": passes, "reason": "r"} for c in CRITERIA}, error=None, cost_usd=0.01)


def test_rejudge_replaces_only_judge_failures(tmp_path):
    run_dir, cases = _make_run_dir(tmp_path)
    _summary(run_dir, [{"case_id": "a", "run_id": "run1-a", "passed": False, "category": "c",
                        "failures": ["judge tone: old", "outcome: wrong"], "judge": {}}])
    report = rejudge_run(run_dir, SETTINGS, cases, judge=_judge(True))
    row = report["cases"][0]
    assert row["failures"] == ["outcome: wrong"] and row["rejudged"] and not row["passed"]
    assert report["rubric_version"] == RUBRIC_VERSION and report["source_rubric_version"] == "v1"
    assert report["judge_cost_usd"] == 0.01


def test_rejudge_can_pass_or_fail_a_run(tmp_path):
    run_dir, cases = _make_run_dir(tmp_path)
    _summary(run_dir, [{"case_id": "a", "run_id": "run1-a", "passed": False,
                        "failures": ["judge tone: old"], "judge": {}}])
    assert rejudge_run(run_dir, SETTINGS, cases, judge=_judge(True))["passed"] == 1
    failed = rejudge_run(run_dir, SETTINGS, cases, judge=_judge(False))
    assert failed["passed"] == 0 and len(failed["cases"][0]["failures"]) == len(CRITERIA)
    assert failed["cases"][0]["dimensions"]["reply_quality"] is False


def test_rejudge_keeps_unjudged_and_errored_runs(tmp_path):
    run_dir, cases = _make_run_dir(tmp_path)
    _summary(run_dir, [{"case_id": "a", "run_id": "run1-a", "passed": True, "failures": [], "judge": None}])
    report = rejudge_run(run_dir, SETTINGS, cases, judge=_judge(False))
    assert report["passed"] == 1 and report["rejudged"] == 0
    _summary(run_dir, [{"case_id": "a", "run_id": "run1-a", "passed": True, "failures": [], "judge": {}}])
    errored = lambda text, settings: SimpleNamespace(verdicts=None, error="boom", cost_usd=None)  # noqa: E731
    report = rejudge_run(run_dir, SETTINGS, cases, judge=errored)
    assert report["passed"] == 1 and report["judge_errors"] == 1
