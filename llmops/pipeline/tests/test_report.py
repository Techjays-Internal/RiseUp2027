import report
from common import mcnemar, metrics

GOLD = ["neutral"] * 12 + ["bullish"] * 4 + ["bearish"] * 4


def run(name, pred, split="test"):
    return {"name": name, "split": split, "shots": 0, **metrics(GOLD, pred), "latency_ms": {"p50": 10.0, "p95": 20.0},
            "items": [{"gold": g, "pred": p} for g, p in zip(GOLD, pred, strict=True)]}


def fixture():
    best = run("best", list(GOLD))                                                    # 20/20
    deployed = run(report.DEPLOYED, ["neutral"] * 12 + ["bullish"] * 4 + ["neutral"] * 4)  # 16/20
    worst = run("worst", ["neutral"] * 20)                                             # 12/20
    return {(r["name"], "test", 0): r for r in (best, deployed, worst)}


def table_rows(md):
    return {l.split("|")[1].strip(): [c.strip() for c in l.split("|")[1:-1]]
            for l in md.splitlines() if l.startswith("| ") and not l.startswith("| Model")}


def test_rows_sorted_by_macro_f1_with_deployed_marked():
    md = report.build(fixture())
    assert list(table_rows(md)) == ["best", f"**{report.DEPLOYED}** (deployed)", "worst"]
    assert "Latency is not compared in this quality table" in md and "Offline scoring" not in md


def test_mcnemar_vs_best_and_vs_deployed():
    runs = fixture()
    rows = table_rows(report.build(runs))
    best, dep, worst = runs[("best", "test", 0)], runs[(report.DEPLOYED, "test", 0)], runs[("worst", "test", 0)]
    p = lambda a, b: report.fmt_p(mcnemar(report.correct(a, GOLD), report.correct(b, GOLD))["p_value"])
    assert rows["worst"][-1] == f"{p(dep, worst)} (-0.200)"
    assert rows["best"][-1] == f"{p(dep, best)} (+0.200)"
    assert rows[f"**{report.DEPLOYED}** (deployed)"][-1] == "— (deployed)"
    assert rows["best"][-2] == "—"                                    # best vs itself
    assert rows["worst"][-2] == p(best, worst)


def test_vs_deployed_dash_when_deployed_model_missing():
    runs = {k: v for k, v in fixture().items() if k[0] != report.DEPLOYED}
    assert table_rows(report.build(runs))["worst"][-1] == "—"


def test_fmt_p():
    assert report.fmt_p(0.0004) == "<0.001" and report.fmt_p(0.05) == "0.050"
