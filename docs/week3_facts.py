"""Numbers for the week 3 write-up, deck and doc, read from committed eval reports only.

Nothing here is typed by hand: every figure comes from evals/reports/*/report.json,
judge.json and evals/labels.json, so the documents can be rebuilt after any new run.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "evals" / "reports"
INR_PER_USD = 93


def _load(d: Path) -> dict:
    return json.loads((d / "report.json").read_text())


def _latest(suffix_part: str) -> Path | None:
    runs = sorted(d for d in REPORTS.iterdir() if (d / "report.json").exists() and suffix_part in d.name)
    return runs[-1] if runs else None


def _rate(results, cases=None):
    rs = [r for r in results if cases is None or r["case"] in cases]
    return (sum(r["passed"] for r in rs) / len(rs)) if rs else None, len(rs)


def _latest_case_rate(results):
    last = {}
    for r in results:
        if r["case"] not in last or r["run"] >= last[r["case"]]["run"]:
            last[r["case"]] = r
    return (sum(x["passed"] for x in last.values()) / len(last), len(last)) if last else (None, 0)


def facts() -> dict:
    f: dict = {"inr": INR_PER_USD}
    cases = json.loads((ROOT / "domains/electricity/evals/cases.json").read_text())["cases"]
    f["n_cases"] = len(cases)
    f["n_holdout"] = sum(c.get("split") == "holdout" for c in cases)
    f["n_fault_cases"] = sum(bool(c.get("faults")) for c in cases)
    f["headline_ids"] = [c["id"] for c in cases[:10]]
    from evals.checks import CATEGORY
    f["n_checks"] = len(CATEGORY)
    f["n_categories"] = len(set(CATEGORY.values()))
    f["categories"] = sorted(set(CATEGORY.values()))
    f["n_tests"] = sum(Path(p).read_text().count("    def test_") for p in (ROOT / "tests").glob("test_*.py"))

    b = _latest("-baseline")
    if b:
        r = _load(b)
        f["baseline"] = {
            "dir": b.name, "model": r["model"], "pass": r["pass_rate"], "runs": r["runs"],
            "by_split": r["pass_rate_by_split"], "by_lang": r["pass_rate_by_language"],
            "by_category": r["failures_by_category"], "by_check": r["pass_rate_by_check"],
            "median_ms": r["median_first_output_ms"], "p90_ms": r["p90_first_output_ms"],
            "avg_tokens": r["avg_tokens"], "avg_cost": r["avg_cost_usd_estimate"],
            "total_cost": r["total_cost_usd_estimate"], "cost_breakdown": r["avg_cost_breakdown_usd"],
            "avg_tool_calls": r["avg_tool_calls"],
            "failed": [(x["case"], x["failure_categories"]) for x in r["results"] if not x["passed"]],
            "headline": _rate(r["results"], set(f["headline_ids"])),
            "latest_case_pass": _latest_case_rate(r["results"]),
            "flaky": r.get("flaky_cases", []), "spread": r.get("pass_rate_spread"),
            "by_repeat": r.get("pass_rate_by_repeat", {}),
            "results": r["results"],
        }
        judged = sorted(d for d in REPORTS.iterdir() if (d / "judge.json").exists())
        j = judged[-1] / "judge.json" if judged else b / "judge.json"
        if j.exists():
            jd = json.loads(j.read_text())
            f["judge"] = {k: jd[k] for k in ("judge_model", "judged", "pass_rate", "mean_scores")}
            verdicts = jd["verdicts"]
            both = [v for v in verdicts.values() if v.get("pass") is not None]
            f["judge"]["code_pass_judge_fail"] = sum(v["code_passed"] and not v["pass"] for v in both)
            f["judge"]["code_fail_judge_pass"] = sum((not v["code_passed"]) and v["pass"] for v in both)
    swaps = sorted(d for d in REPORTS.iterdir() if (d / "report.json").exists() and "-swap-" in d.name)
    if len(swaps) > 1:
        first = _load(swaps[0])
        f["swap_before"] = {"dir": swaps[0].name, "pass": _rate(first["results"])[0], "runs": len(first["results"]),
                            "by_category": first["failures_by_category"]}
    s = _latest("-swap-")
    if s and b:
        r = _load(s)
        common = {x["case"] for x in r["results"]}
        base = _load(b)
        bm = [x for x in base["results"] if x["case"] in common]
        import statistics as st
        med = lambda rs: round(st.median([x["summary"]["first_output_ms_median"] for x in rs
                                          if x["summary"].get("first_output_ms_median")] or [0]))
        f["swap"] = {
            "dir": s.name, "model": r["model"], "base_model": base["model"], "cases": len(common),
            "pass": _rate(r["results"])[0], "base_pass": _rate(bm)[0],
            "median_ms": med(r["results"]), "base_median_ms": med(bm),
            "avg_cost": round(st.mean(x["summary"]["cost_usd_estimate"] for x in r["results"]), 4),
            "base_avg_cost": round(st.mean(x["summary"]["cost_usd_estimate"] for x in bm), 4),
            "avg_tokens": round(st.mean(x["summary"]["tokens_in"] + x["summary"]["tokens_out"] for x in r["results"])),
            "base_avg_tokens": round(st.mean(x["summary"]["tokens_in"] + x["summary"]["tokens_out"] for x in bm)),
            "by_category": r["failures_by_category"],
            "flipped": sorted(c for c in common
                              if {x["passed"] for x in r["results"] if x["case"] == c}
                              != {x["passed"] for x in bm if x["case"] == c}),
        }
    a = _latest("-ablation-")
    if a and b:
        r = _load(a)
        common = {x["case"] for x in r["results"]}
        base = _load(b)
        f["ablation"] = {"dir": a.name, "disabled": r.get("disabled_tools"), "cases": len(common),
                         "pass": _rate(r["results"])[0],
                         "base_pass": _rate([x for x in base["results"] if x["case"] in common])[0],
                         "by_category": r["failures_by_category"]}
    lab = ROOT / "evals" / "labels.json"
    if lab.exists():
        from evals.judge import agreement
        f["agreement"] = agreement()
    return f


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT))
    out = facts()
    out.get("baseline", {}).pop("results", None)
    print(json.dumps(out, indent=2, ensure_ascii=False))
