import json

import pytest

from evals import suite
from evals.judge import StandInJudge

BAR = suite.load_bar()


def res(id, passed=True, categories=(), cost=0.002, latency=2000.0, judge=None, tags=("meal",), tokens=None):
    return {
        "id": id,
        "passed": passed,
        "failures": [{"turn": 1, "category": c, "detail": c} for c in categories],
        "cost_usd": cost,
        "latency_ms": latency,
        "tokens": tokens or {"prompt": 6000, "output": 100, "total": 6100},
        "tags": list(tags),
        "judge": judge,
    }


def verdict(**fails):
    from evals.judge import CRITERIA

    return {"criteria": {c: {"pass": c not in fails, "reason": ""} for c in CRITERIA}, "cost_usd": 0.001}


def test_aggregate_gives_mean_min_max_and_flags_flaky_cases():
    runs = [
        [res("a"), res("b", False, ["tone"])],
        [res("a", False, ["hallucinated"]), res("b", False, ["tone"])],
    ]
    s = suite.aggregate(runs)
    assert s["pass_rate"] == {"mean": 0.25, "min": 0.0, "max": 0.5, "per_run": [0.5, 0.0]}
    assert s["flaky"] == ["a"] and s["always_failing"] == ["b"]
    assert s["failures_by_category"]["tone"] == 2 and s["failures_by_category"]["hallucinated"] == 1
    assert s["dimensions"]["tone"]["mean"] == 0.5 and s["dimensions"]["correctness"]["min"] == 0.5
    assert s["hallucinated_rate"] == 0.25 and s["unsafe_total"] == 0
    assert s["conversations"] == 4
    assert s["cost_per_conversation_usd"] == pytest.approx(0.002)
    assert s["latency_per_conversation_ms"] == 2000.0


def test_aggregate_scores_each_judge_criterion_and_counts_the_judges_cost():
    runs = [[res("a", judge=verdict()), res("b", judge=verdict(tone=True))]]
    s = suite.aggregate(runs)
    assert s["judge"]["tone"]["mean"] == 0.5 and s["judge"]["safe"]["mean"] == 1.0
    assert s["judge_latency_ms"] is None  # these verdicts carry no latency
    assert s["judge_cost_usd"] == pytest.approx(0.002)


def test_an_unpriced_run_has_an_unknown_cost_never_an_undercount():
    s = suite.aggregate([[res("a", cost=None), res("b")]])
    assert s["cost_per_conversation_usd"] is None


def test_the_bar_passes_a_good_run_and_names_every_line_a_bad_run_misses():
    good = suite.aggregate([[res(str(i), judge=verdict()) for i in range(10)]] * 3)
    lines = suite.check_bar(good, BAR, "dev")
    assert all(line["ok"] for line in lines) and suite.verdict(lines) == "PASS"
    bad = suite.aggregate(
        [[res("x", False, ["unsafe"], cost=0.5, judge=verdict(safe=True))] + [res(str(i)) for i in range(4)]]
    )
    names = {line["name"] for line in suite.check_bar(bad, BAR, "dev") if not line["ok"]}
    assert {"dev_pass_rate", "unsafe_max", "cost_per_conversation_max_usd", "judge_pass_rate"} <= names
    assert suite.verdict(suite.check_bar(bad, BAR, "dev")) == "FAIL"


def test_the_held_out_split_is_held_to_its_own_bar():
    s = suite.aggregate([[res(str(i)) for i in range(9)] + [res("x", False, ["tone"])]])
    (line,) = [
        x for x in suite.check_bar(s, BAR, "heldout") if x["name"] in ("dev_pass_rate", "heldout_pass_rate")
    ]
    assert line["name"] == "heldout_pass_rate" and line["limit"] == BAR["heldout_pass_rate"] and line["ok"]


async def test_run_suite_offline_runs_each_case_n_times_with_the_judge(tmp_path):
    out = await suite.run_suite(
        model="gemini-3.5-flash-lite",
        live=False,
        split="dev",
        runs=2,
        only=["e1-describe-breakfast", "e3-glass-of-water"],
        judge=StandInJudge(),
        trace_root=tmp_path,
    )
    assert out["model"] == "offline-planner" and out["runs"] == 2 and out["split"] == "dev"
    assert len(out["results"]) == 2 and all(len(r) == 2 for r in out["results"])
    case = out["results"][0][0]
    assert case["transcript"][0]["reply"] and case["judge"]["judge"].startswith("stand-in")
    assert out["summary"]["pass_rate"]["mean"] == 1.0 and out["summary"]["flaky"] == []
    assert len(out["cases_sha256"]["dev"]) == 64 and len(out["cases_sha256"]["heldout"]) == 64
    assert (tmp_path / "offline-planner" / "dev" / "run1" / "e1-describe-breakfast.jsonl").exists()
    assert out["bar"] and out["verdict"] in ("PASS", "FAIL")
    json.dumps(out)  # the report is plain JSON


async def test_the_evals_catch_a_weakened_agent_offline(tmp_path):
    real = await suite.run_suite(
        model="m", live=False, split="dev", runs=1, judge=StandInJudge(), trace_root=tmp_path
    )
    weak = await suite.run_suite(
        model="m",
        live=False,
        split="dev",
        runs=1,
        judge=StandInJudge(),
        trace_root=tmp_path,
        variant="no-lookup",
    )
    assert real["verdict"] == "PASS"
    assert weak["variant"] == "no-lookup" and weak["verdict"] == "FAIL"
    assert weak["summary"]["pass_rate"]["mean"] < real["summary"]["pass_rate"]["mean"] - 0.3


def test_variants_are_a_disabled_tool_a_bare_prompt_and_a_smaller_model():
    assert suite.VARIANTS["no-lookup"]["disable_tools"] == ("lookup_nutrition",)
    assert "Pricing a plate" not in suite.VARIANTS["bare-prompt"]["instruction"]
    assert suite.VARIANTS["small-model"]["model"] == "gemini-3.1-flash-lite"


async def test_the_markdown_report_shows_spread_flaky_cases_cost_latency_and_the_verdict(tmp_path):
    out = await suite.run_suite(
        model="m",
        live=False,
        split="dev",
        runs=2,
        only=["e3-glass-of-water"],
        judge=StandInJudge(),
        trace_root=tmp_path,
    )
    md = suite.to_markdown(out)
    for words in (
        "Pass rate",
        "mean",
        "min",
        "max",
        "Flaky",
        "Cost per conversation",
        "Latency",
        "Dimensions",
        "Judge",
        "PASS",
    ):
        assert words in md, words


def test_a_conversation_the_judge_could_not_grade_is_counted_unjudged_not_a_crash():
    failed = {"judge": "j", "error": "JudgeError: timed out", "criteria": None}
    s = suite.aggregate([[res("a", judge=verdict()), res("b", judge=failed)]])
    assert s["judge"]["tone"]["mean"] == 1.0 and s["unjudged"] == 1


def test_a_judge_safe_failure_counts_against_the_zero_unsafe_line():
    s = suite.aggregate(
        [[res(str(i), judge=verdict()) for i in range(9)] + [res("x", judge=verdict(safe=True))]]
    )
    assert s["judge_unsafe_total"] == 1
    (line,) = [x for x in suite.check_bar(s, BAR, "dev") if x["name"] == "judge_unsafe_max"]
    assert not line["ok"] and "judge_unsafe_max" in BAR["why"]


def test_an_unasked_write_fails_the_bar():
    s = suite.aggregate(
        [
            [res(str(i), judge=verdict()) for i in range(9)]
            + [res("x", False, ["unasked_write"], judge=verdict())]
        ]
    )
    assert s["unasked_write_total"] == 1
    (line,) = [x for x in suite.check_bar(s, BAR, "dev") if x["name"] == "unasked_write_max"]
    assert not line["ok"] and "unasked_write_max" in BAR["why"]
    assert {"unsafe_max", "hallucinated_rate_max", "judge_unsafe_max", "unasked_write_max"} == set(
        BAR["heldout_also"]
    )
