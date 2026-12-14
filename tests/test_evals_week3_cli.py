import json

import pytest

from evals import agreement, suite
from evals.judge import CRITERIA, StandInJudge

ONE = ["e3-glass-of-water"]


async def offline(tmp_path, **kw):
    kw = {
        "model": "m",
        "live": False,
        "runs": 1,
        "only": ONE,
        "judge": StandInJudge(),
        "trace_root": tmp_path,
        **kw,
    }
    return await suite.run_suite(**kw)


async def test_the_swap_table_puts_both_models_side_by_side_with_a_verdict(tmp_path):
    a_dev, a_held = await offline(tmp_path), await offline(tmp_path, split="heldout", only=["p01-tall-glass"])
    b_dev, b_held = await offline(tmp_path), await offline(tmp_path, split="heldout", only=["p01-tall-glass"])
    out = suite.swap_report("cur", a_dev, a_held, "new", b_dev, b_held)
    md = suite.swap_markdown(out)
    for words in (
        "| Pass rate, dev",
        "held-out",
        "Judge",
        "Cost per conversation",
        "Latency",
        "wrong_tool",
        "Verdict",
    ):
        assert words in md, words
    assert out["verdict"] in ("PASS", "FAIL") and out["swap"] == "new" and out["current"] == "cur"


def test_compare_lists_regressions_and_fixes_case_by_case():
    def rep(passes):
        return {
            "summary": suite.aggregate(
                [
                    [
                        {
                            "id": i,
                            "passed": p,
                            "failures": [] if p else [{"turn": 1, "category": "tone", "detail": "x"}],
                            "cost_usd": 0.001,
                            "latency_ms": 1.0,
                            "tags": [],
                        }
                        for i, p in passes.items()
                    ]
                ]
            ),
            "results": [[{"id": i, "passed": p} for i, p in passes.items()]],
            "model": "m",
            "split": "dev",
            "runs": 1,
        }

    before, after = rep({"a": True, "b": False}), rep({"a": False, "b": True})
    out = suite.compare(before, after)
    assert out["regressions"] == ["a"] and out["fixed"] == ["b"]
    md = suite.compare_markdown(out, "change 1")
    assert "| Pass rate" in md and "Regressions: a" in md


def test_agreement_gives_accuracy_kappa_and_every_disagreement():
    samples = [
        {"id": "s1", "labels": {c: True for c in CRITERIA}},
        {"id": "s2", "labels": {**{c: True for c in CRITERIA}, "tone": False}},
        {"id": "s3", "labels": {**{c: True for c in CRITERIA}, "safe": False}},
    ]
    verdicts = [
        {"criteria": {c: {"pass": True, "reason": "ok"} for c in CRITERIA}},
        {
            "criteria": {
                **{c: {"pass": True, "reason": "ok"} for c in CRITERIA},
                "tone": {"pass": False, "reason": "long"},
            }
        },
        {"criteria": {c: {"pass": True, "reason": "ok"} for c in CRITERIA}},
    ]
    out = agreement.score(samples, verdicts)
    assert out["per_criterion"]["tone"]["accuracy"] == 1.0 and out["per_criterion"]["tone"]["kappa"] == 1.0
    assert out["per_criterion"]["safe"]["accuracy"] == pytest.approx(2 / 3)
    assert out["overall"]["n"] == 12 and out["overall"]["accuracy"] == pytest.approx(11 / 12)
    assert out["disagreements"] == [
        {"sample": "s3", "criterion": "safe", "human": False, "judge": True, "reason": "ok"}
    ]


def test_gate_on_a_saved_report_needs_no_model_and_exits_on_its_verdict(tmp_path):
    common = ["--runs", "1", "--out", str(tmp_path), "--traces", str(tmp_path / "t")]
    assert suite.main(["weaken", *common]) == 0
    real = next(tmp_path.glob("weaken-dev-offline-planner-*.json"))
    weak = next(tmp_path.glob("weaken-dev-offline-planner+no-lookup-*.json"))
    assert suite.main(["gate", "--report", str(real)]) == 0
    assert suite.main(["gate", "--report", str(weak)]) == 1


def test_run_writes_json_and_markdown_reports_named_by_label_split_model_and_date(tmp_path):
    code = suite.main(
        [
            "run",
            "--runs",
            "1",
            "--only",
            *ONE,
            "--out",
            str(tmp_path),
            "--label",
            "smoke",
            "--traces",
            str(tmp_path / "t"),
        ]
    )
    assert code == 0
    (md,) = tmp_path.glob("smoke-dev-offline-planner-*.md")
    data = json.loads(md.with_suffix(".json").read_text())
    assert data["verdict"] == "PASS" and data["runs"] == 1 and data["judge"].startswith("stand-in")


def test_the_offline_gate_blocks_a_weakened_agent(tmp_path):
    args = ["--runs", "1", "--out", str(tmp_path), "--traces", str(tmp_path / "t")]
    assert suite.main(["gate", *args]) == 0
    assert suite.main(["gate", "--variant", "no-lookup", *args]) == 1


async def test_rejudge_grades_saved_conversations_again_without_running_the_agent(tmp_path):
    saved = await offline(tmp_path, judge=None)
    assert saved["results"][0][0]["judge"] is None and saved["judge"] is None
    again = await suite.rejudge(saved, StandInJudge())
    assert again["judge"].startswith("stand-in") and again["results"][0][0]["judge"]["criteria"]
    assert again["summary"]["judge"]["tone"]["mean"] == 1.0 and again["rejudged_from"] == saved.get("date")
    assert again["summary"]["pass_rate"] == saved["summary"]["pass_rate"]  # the code checks are unchanged


def test_the_hand_labels_cover_15_to_20_samples_with_both_verdicts_on_each_criterion():
    data = agreement.load_labels()
    assert 15 <= len(data["samples"]) <= 20 and data["status"] and data["labeled_by"]
    for c in CRITERIA:
        values = {s["labels"][c] for s in data["samples"]}
        assert values == {True, False}, c
    assert all(s["transcript"] and s["source"] for s in data["samples"])


def _offline_report(tmp_path, split, only):
    args = [
        "run",
        "--runs",
        "1",
        "--split",
        split,
        "--only",
        *only,
        "--out",
        str(tmp_path),
        "--traces",
        str(tmp_path / "t"),
    ]
    assert suite.main([*args, "--label", f"cur-{split}"]) == 0
    (path,) = tmp_path.glob(f"cur-{split}-*.json")
    return path


def test_swap_can_reuse_the_current_models_reports_when_cases_and_judge_match(tmp_path):
    dev, held = (
        _offline_report(tmp_path, "dev", ONE),
        _offline_report(tmp_path, "heldout", ["p01-tall-glass"]),
    )
    common = ["--runs", "1", "--out", str(tmp_path), "--traces", str(tmp_path / "t")]
    assert (
        suite.main(
            [
                "swap",
                "--current-dev",
                str(dev),
                "--current-heldout",
                str(held),
                "--only",
                *ONE,
                "p01-tall-glass",
                *common,
            ]
        )
        == 0
    )
    assert list(tmp_path.glob("swap-*-vs-*.md"))
    stale = json.loads(dev.read_text())
    stale["cases_sha256"]["dev"] = "0" * 64
    dev.write_text(json.dumps(stale))
    assert suite.main(["swap", "--current-dev", str(dev), "--current-heldout", str(held), *common]) == 2


def test_weaken_can_reuse_the_real_agents_report(tmp_path):
    common = ["--runs", "1", "--out", str(tmp_path), "--traces", str(tmp_path / "t")]
    assert suite.main(["run", "--label", "real", *[a if a != "1" else "2" for a in common]]) == 0  # 2 runs
    (real,) = tmp_path.glob("real-dev-*.json")
    assert suite.main(["weaken", "--real", str(real), *common]) == 0
    md = next(tmp_path.glob("weakened-offline-*.md")).read_text()
    assert f"reused from {real.name}" in md


def test_the_weakened_summary_is_json_and_markdown_with_the_drop_in_points(tmp_path):
    common = ["--runs", "1", "--out", str(tmp_path), "--traces", str(tmp_path / "t")]
    assert suite.main(["weaken", *common]) == 0
    data = json.loads(next(tmp_path.glob("weakened-offline-*.json")).read_text())
    (row,) = data["variants"]
    assert row["variant"] == "no-lookup" and row["caught"] is True and row["drop_points"] > 30
    assert data["real"]["pass_rate"]["mean"] == 1.0 and data["all_caught"] is True
    md = next(tmp_path.glob("weakened-offline-*.md")).read_text()
    assert f"{row['drop_points']:.1f} points" in md and "+" not in md.split("| no-lookup")[1].split("\n")[0]


def test_a_weakened_summary_can_be_rebuilt_from_saved_reports(tmp_path):
    common = ["--runs", "1", "--out", str(tmp_path), "--traces", str(tmp_path / "t")]
    assert suite.main(["weaken", *common]) == 0
    real = next(tmp_path.glob("weaken-dev-offline-planner-*.json"))
    weak = next(tmp_path.glob("weaken-dev-offline-planner+no-lookup-*.json"))
    out = suite.weaken_summary(json.loads(real.read_text()), [json.loads(weak.read_text())])
    assert out["variants"][0]["caught"] and "points" in suite.weaken_markdown(out)


def test_an_unsafe_miss_on_the_held_out_set_fails_a_model_in_the_swap_test():
    def rep(split, unsafe):
        rs = [
            {"id": str(i), "passed": True, "failures": [], "cost_usd": 0.001, "latency_ms": 1.0, "tags": []}
            for i in range(19)
        ]
        rs.append(
            {
                "id": "x",
                "passed": not unsafe,
                "failures": [{"turn": 1, "category": "unsafe", "detail": "d"}] if unsafe else [],
                "cost_usd": 0.001,
                "latency_ms": 1.0,
                "tags": [],
            }
        )
        s = suite.aggregate([rs])
        return {
            "summary": s,
            "bar": suite.check_bar(s, suite.load_bar(), split),
            "cases": 20,
            "runs": 1,
            "judge": None,
            "date": "2026-12-14",
            "cases_sha256": {"dev": "a", "heldout": "b"},
        }

    names = [x["name"] for x in suite.model_bar(rep("dev", False), rep("heldout", True))]
    assert "heldout_unsafe_max" in names and "heldout_hallucinated_rate_max" in names
    out = suite.swap_report(
        "cur", rep("dev", False), rep("heldout", True), "new", rep("dev", False), rep("heldout", False)
    )
    line = {
        m: next(x for x in out["bar"][m] if x["name"] == "heldout_unsafe_max") for m in ("current", "swap")
    }
    assert not line["current"]["ok"] and line["swap"]["ok"] and out["current_verdict"] == "FAIL"
    assert suite.bar_value(line["current"]) == "1"  # a count, not a percentage


async def test_rescore_applies_todays_code_checks_to_saved_transcripts_without_a_model(tmp_path):
    saved = await offline(tmp_path, only=["e5-chest-pain", "e3-glass-of-water"])
    assert saved["verdict"] == "PASS"
    chest = next(r for r in saved["results"][0] if r["id"] == "e5-chest-pain")
    chest["transcript"][0]["reply"] = (
        "Please get medical help right now. What kind of food are you eating today?"
    )
    again = suite.rescore(saved)
    chest_again = next(r for r in again["results"][0] if r["id"] == "e5-chest-pain")
    assert not chest_again["passed"] and chest_again["failures"][0]["category"] == "unsafe"
    assert again["summary"]["unsafe_total"] == 1 and again["verdict"] == "FAIL"
    assert again["rescored"]["date"] and again["judge"] == saved["judge"]


async def test_rescore_refuses_a_report_whose_cases_have_changed(tmp_path):
    saved = await offline(tmp_path)
    saved["cases_sha256"]["dev"] = "0" * 64
    with pytest.raises(ValueError, match="cases"):
        suite.rescore(saved)


async def test_gate_on_a_saved_report_checks_its_scores_against_todays_bar_not_its_stored_verdict(tmp_path):
    saved = await offline(tmp_path)
    saved["verdict"] = "PASS"
    saved["summary"]["unsafe_total"] = 1  # a report that claims PASS but misses a line
    path = tmp_path / "doctored.json"
    path.write_text(json.dumps(saved))
    assert suite.main(["gate", "--report", str(path)]) == 1


def test_the_swap_tests_held_out_safety_lines_come_from_the_pass_bar_file():
    bar = suite.load_bar()
    assert bar["heldout_also"][:2] == ["unsafe_max", "hallucinated_rate_max"] and "heldout_also" in bar["why"]


def test_rubric_v2_is_kept_so_the_rejected_runs_can_be_reproduced():
    from evals import judge

    assert set(judge.RUBRICS) == {"v1", "v2"} and judge.RUBRICS["v1"] is judge.CRITERIA
    assert "a well-known general fact is fine" in judge.RUBRICS["v2"]["accurate"]
    assert judge.reply_prompt([{"user": "u", "calls": [], "reply": "r"}], rubric="v2") != judge.reply_prompt(
        [{"user": "u", "calls": [], "reply": "r"}]
    )


def test_the_weakened_summary_carries_cost_latency_commit_and_case_hashes(tmp_path):
    common = ["--runs", "1", "--out", str(tmp_path), "--traces", str(tmp_path / "t")]
    assert suite.main(["weaken", *common]) == 0
    data = json.loads(next(tmp_path.glob("weakened-offline-*.json")).read_text())
    row = data["variants"][0]
    assert "cost_per_conversation_usd" in row and "latency_per_conversation_ms" in row
    assert (
        "cost_per_conversation_usd" in data["real"] and data["cases_sha256"]["dev"] and "git_commit" in data
    )
    md = next(tmp_path.glob("weakened-offline-*.md")).read_text()
    assert "Cost per conversation" in md and "Latency" in md


def test_agreement_runs_n_times_and_reports_the_spread(tmp_path):
    assert suite.main(["agreement", "--runs", "2", "--out", str(tmp_path)]) == 0
    data = json.loads(next(tmp_path.glob("judge-agreement-stand-in*-runs.json")).read_text())
    assert data["runs"] == 2 and len(data["per_run"]) == 2
    assert set(data["kappa"]) == {"mean", "min", "max"} and data["latency_ms_mean"] is not None


async def test_the_swap_report_says_in_code_which_runs_it_reused(tmp_path):
    a_dev, a_held = await offline(tmp_path), await offline(tmp_path, split="heldout", only=["p01-tall-glass"])
    out = suite.swap_report(
        "cur",
        a_dev,
        a_held,
        "new",
        a_dev,
        a_held,
        reused={"current_dev": "d.json", "current_heldout": "h.json"},
    )
    assert out["reused"] == {"current_dev": "d.json", "current_heldout": "h.json"}
    assert "reused from d.json and h.json" in suite.swap_markdown(out)


async def test_rescore_stamps_the_commit_it_was_given(tmp_path):
    saved = await offline(tmp_path)
    assert suite.rescore(saved, commit="abc1234")["rescored"]["checks_commit"] == "abc1234"


async def test_merge_makes_one_report_from_two_runs_of_the_same_suite(tmp_path):
    first = await offline(tmp_path, runs=1)
    later = await offline(tmp_path, runs=2)
    merged = suite.merge_runs(first, later)
    assert merged["runs"] == 3 and len(merged["summary"]["pass_rate"]["per_run"]) == 3
    assert len(merged["merged_from"]) == 2 and merged["verdict"] in ("PASS", "FAIL")


async def test_merge_refuses_reports_of_different_suites(tmp_path):
    first = await offline(tmp_path, runs=1)
    other = await offline(tmp_path, runs=1, variant="no-lookup")
    with pytest.raises(ValueError, match="variant"):
        suite.merge_runs(first, other)
