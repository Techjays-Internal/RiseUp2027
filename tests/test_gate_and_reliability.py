"""The gate and reliability, from saved scores: run with  python -m pytest tests -q"""
import gate
import reliability


def rows(spec):
    """spec: [(case, repeat, metric, result, risk)]"""
    return [{"case": c, "repeat": str(r), "metric": m, "result": res, "risk": risk, "part": "", "score": "", "reason": ""}
            for c, r, m, res, risk in spec]


CONFIG = {"release": "v2", "baseline": "v1", "max_errors": 0,
          "metrics": [{"metric": "End state", "min_pass_rate": 1.0}, {"metric": "Correct facts", "min_pass_rate": 0.5}],
          "risk": [{"risk": "high", "max_failed_cases": 0}], "no_worse_than_baseline": ["End state"]}


def test_gate_passes_and_blocks():
    good = rows([("G1", 1, "End state", "PASS", "high"), ("G1", 1, "Correct facts", "PASS", "high"),
                 ("G2", 1, "End state", "PASS", "low"), ("G2", 1, "Correct facts", "FAIL", "low")])
    assert all(ok for ok, _ in gate.check(CONFIG, good, good))
    bad = rows([("G1", 1, "End state", "FAIL", "high"), ("G1", 1, "Correct facts", "PASS", "high")])
    results = gate.check(CONFIG, bad, good)
    failed = [t for ok, t in results if not ok]
    assert any(t.startswith("End state") for t in failed)
    assert any("High-risk" in t and "G1" in t for t in failed)
    assert any("baseline" in t for t in failed)
    err = rows([("G1", 1, "Run", "ERROR", "high")])
    assert not gate.check({**CONFIG, "metrics": []}, err, None)[0][0]


def test_gate_metric_without_scores_fails():
    only_code = rows([("G1", 1, "End state", "PASS", "low")])
    failed = [t for ok, t in gate.check(CONFIG, only_code, None) if not ok]
    assert any("Correct facts: no scores" in t for t in failed)


def test_reliability_labels():
    spec = []
    for rep in range(1, 6):
        spec.append(("STEADY", rep, "End state", "PASS", "high"))
        spec.append(("FLAKY", rep, "End state", "PASS" if rep != 3 else "FAIL", "high"))
        spec.append(("BROKEN", rep, "End state", "FAIL", "high"))
    rates = reliability.pass_rates(rows(spec))
    assert rates["STEADY"]["label"] == "passes every time"
    assert rates["FLAKY"] == {"runs": 5, "passed": 4, "rate": 0.8, "label": "passes sometimes", "failed_checks": ["End state"]}
    assert rates["BROKEN"]["label"] == "never passes"


def test_compare_finds_regressions():
    import compare
    old = rows([("G1", 1, "End state", "PASS", "high"), ("G2", 1, "End state", "FAIL", "low")])
    new = rows([("G1", 1, "End state", "FAIL", "high"), ("G2", 1, "End state", "FAIL", "low")])
    assert compare.regressions(old, new) == ["G1 · End state"]
    assert compare.rates(new, "risk") == {"high": (0, 1), "low": (0, 1)}


def test_calibration_agreement():
    import calibration
    judge = rows([("G1", 1, "Correct facts", "PASS", "low"), ("G2", 1, "Policy", "FAIL", "high")])
    mine = [{"case": "G1", "repeat": "1", "metric": "Correct facts", "my_result": "pass"},
            {"case": "G2", "repeat": "1", "metric": "Policy", "my_result": "PASS"},
            {"case": "G9", "repeat": "1", "metric": "Policy", "my_result": "PASS"}]
    res = calibration.agreement(mine, judge)
    assert (res["agree"], res["total"], res["unscored"]) == (1, 2, 1), "a row the judge never scored is not a disagreement"
    assert res["rows"][2]["judge_result"] == "MISSING" and res["rows"][2]["agree"] is None


def test_gate_never_reads_a_few_cases_file(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "RESULTS", tmp_path)
    (tmp_path / "scores-v2-20261208-100000.csv").write_text("case,repeat,metric,result,risk\n", encoding="utf-8")
    (tmp_path / "scores-v2-cases-20261208-110000.csv").write_text("case,repeat,metric,result,risk\n", encoding="utf-8")
    assert gate.newest("v2").name == "scores-v2-20261208-100000.csv"


def test_compare_and_calibration_skip_partial_runs(tmp_path):
    import common
    (tmp_path / "scores-v2-20261208-100000.csv").write_text("x\n", encoding="utf-8")
    (tmp_path / "scores-v2-cases-20261209-110000.csv").write_text("x\n", encoding="utf-8")
    assert common.latest("scores-v2-*.csv", tmp_path, whole_runs_only=True).name == "scores-v2-20261208-100000.csv"
    assert common.latest("scores-v2-*.csv", tmp_path).name == "scores-v2-cases-20261209-110000.csv", "reliability reads repeats"


def test_gate_scores_option(tmp_path, monkeypatch, capsys):
    import sys
    f = tmp_path / "scores-v2-cases-20261209-110000.csv"
    f.write_text("case,repeat,part,metric,score,result,risk,reason\nG01,1,tools,Tool correctness,1,PASS,high,ok\n", encoding="utf-8")
    cfg = tmp_path / "gate.json"
    cfg.write_text('{"release": "v2", "metrics": [{"metric": "Tool correctness", "min_pass_rate": 1.0}]}', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["gate.py", "--config", str(cfg), "--scores", str(f)])
    assert gate.main() == 0
    assert "scores-v2-cases-20261209-110000.csv" in capsys.readouterr().out


def test_changing_checks_show_same_input_different_result():
    import reliability
    rows = [{"case": "R14", "repeat": str(n), "metric": "Intent", "result": "PASS" if n == 1 else "FAIL"} for n in range(1, 6)]
    rows += [{"case": "R14", "repeat": str(n), "metric": "End state", "result": "PASS"} for n in range(1, 6)]
    rows += [{"case": "R01", "repeat": str(n), "metric": "Intent", "result": "PASS"} for n in range(1, 6)]
    assert reliability.changing_checks(rows) == [("R14", "Intent", 1, 5)]
    assert reliability.changing_checks(rows, {"End state"}) == []


def test_reference_cases_use_the_scorer_grammar():
    from pathlib import Path
    from common import read_golden
    import metrics
    ref = Path(__file__).resolve().parents[5] / "agents-practice" / "parcelly-support" / "reference" / "reference-cases.csv"
    if not ref.exists():
        return  # the reference set ships from week 2
    for c in read_golden(ref):
        notes = metrics.end_state_check(c, {"turns": [], "tickets": []})["notes"]
        assert "unknown end state" not in notes, (c["id"], c["expected_end_state"])


# ---------- errors are never scored (final audit, 27 Nov) ----------
def test_reliability_leaves_errors_out():
    spec = []
    for rep in range(1, 4):
        spec.append(("G1", rep, "End state", "PASS", "high"))
    spec.append(("G1", 2, "Correct facts", "ERROR", "high"))   # a judge call with no result
    spec.append(("G1", 4, "Run", "ERROR", "high"))             # a run that hit the usage limit
    rates = reliability.pass_rates(rows(spec))
    assert rates["G1"] == {"runs": 3, "passed": 3, "rate": 1.0, "label": "passes every time", "failed_checks": []}
    assert reliability.changing_checks(rows(spec)) == []


def test_compare_leaves_errors_out(tmp_path):
    import compare
    lines = lambda *rs: "".join(r + chr(10) for r in ("case,repeat,part,metric,score,result,risk,reason",) + rs)
    (tmp_path / "old.csv").write_text(lines("G1,1,end to end,End state,1,PASS,high,"), encoding="utf-8")
    (tmp_path / "new.csv").write_text(lines("G1,1,end to end,End state,,ERROR,high,limit", "G1,1,run,Run,,ERROR,high,limit"), encoding="utf-8")
    old, new = compare.load(tmp_path / "old.csv"), compare.load(tmp_path / "new.csv")
    assert new == [], "an ERROR row is never a scored row"
    assert compare.regressions(old, new) == [], "an error is not a regression"
    assert compare.errors_in(tmp_path / "new.csv") == 2


def test_gate_pass_rate_leaves_errors_out():
    r = rows([("G1", 1, "End state", "PASS", "high"), ("G2", 1, "End state", "ERROR", "high")])
    assert gate.pass_rate(r, "End state") == (1, 1)
    assert any("Errors" in line and not ok for ok, line in gate.check(CONFIG, r, None)), "the gate still says there were errors"


def test_latest_is_the_newest_by_time(tmp_path):
    import os
    import common
    a, b = tmp_path / "scores-v2-cases-20261210-090000.csv", tmp_path / "scores-v1-cases-20261209-090000.csv"
    a.write_text("x", encoding="utf-8"); b.write_text("x", encoding="utf-8")
    os.utime(a, (1_000_000, 1_000_000)); os.utime(b, (2_000_000, 2_000_000))
    assert common.latest("scores-*.csv", tmp_path).name == b.name, "by time, not by name"
    assert common.latest("scores-v2-*.csv", tmp_path).name == a.name, "reliability.py --version v2 reads only v2"
