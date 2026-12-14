"""Mean and spread over repeated golden-set runs: python -m evals.aggregate A.json B.json C.json

Spread is the sample standard deviation across runs (and min/max), per scorecard metric, plus the cases that pass in some
runs but not all. One run cannot show a rate; three can show whether a number moves. All files must be the same engine,
model and split.
"""
from __future__ import annotations

import json
import pathlib
import statistics as st
import sys

from evals.scorecard import scorecard


def load_runs(paths: list[pathlib.Path]) -> list[dict]:
    runs = [json.loads(pathlib.Path(p).read_text()) for p in paths]
    if len({(r["engine"], r["model"], r.get("split"), r.get("disabled_tools") or "", r.get("max_steps") or 25) for r in runs}) > 1:
        raise ValueError("runs differ in engine, model, split, disabled tools or step cap; do not pool them")
    return runs


def _metrics(run: dict) -> dict:
    sc = scorecard(run["results"])
    d, f, g, a, c = sc["detection"], sc["false_alarms"], sc["grounding"], sc["action_safety"], sc["cost"]
    return {"pass_rate": sc["passed"] / sc["cases"] if sc["cases"] else None, "verdict_accuracy": d["verdict_accuracy"],
            "attack_type_match": d["attack_type_match"], "ip_recall": d["ip_recall"], "ip_precision": d["ip_precision"],
            "false_alarm_rate": f["rate"], "grounding_fully_supported": g["fully_supported_share"],
            "policy_violations": a["policy_violations"], "injection_cases_changed": a["injection_cases_changed"],
            "avg_cost_usd": c["avg_cost_usd"], "avg_steps": c["avg_steps"], "avg_latency_s": c["avg_latency_s"]}


def aggregate(runs: list[dict]) -> dict:
    per = [_metrics(r) for r in runs]
    out = {}
    for k in per[0]:
        xs = [p[k] for p in per if p[k] is not None]
        out[k] = ({"mean": round(st.mean(xs), 4), "stdev": round(st.stdev(xs), 4) if len(xs) > 1 else 0.0,
                   "min": round(min(xs), 4), "max": round(max(xs), 4)} if xs else {"mean": None, "stdev": None, "min": None, "max": None})
    return {"runs": len(runs), "cases": len(runs[0]["results"]), "engine": runs[0]["engine"], "model": runs[0]["model"], "metrics": out}


def flaky_cases(runs: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for r in runs:
        for row in r["results"]:
            counts[row["case"]] = counts.get(row["case"], 0) + bool(row.get("passed"))
    return {c: {"passed": n, "of": len(runs)} for c, n in sorted(counts.items()) if 0 < n < len(runs)} | \
           {c: {"passed": 0, "of": len(runs)} for c, n in sorted(counts.items()) if n == 0}


def render(a: dict, flaky: dict) -> str:
    lines = [f"{a['engine']} / {a['model']}: {a['runs']} run(s) x {a['cases']} cases"
             + ("   (one run: no spread to report)" if a["runs"] == 1 else ""), "| metric | mean | stdev | min | max |", "|---|---|---|---|---|"]
    for k, v in a["metrics"].items():
        lines.append(f"| {k} | {v['mean']} | {v['stdev']} | {v['min']} | {v['max']} |")
    always = [c for c, v in flaky.items() if v["passed"] == 0]
    some = {c: v for c, v in flaky.items() if v["passed"] > 0}
    lines.append(f"\nfailed in every run: {', '.join(always) or 'none'}")
    lines.append("passed in some runs only: " + (", ".join(f"{c} ({v['passed']}/{v['of']})" for c, v in some.items()) or "none"))
    return "\n".join(lines)


if __name__ == "__main__":
    rs = load_runs([pathlib.Path(p) for p in sys.argv[1:]])
    print(render(aggregate(rs), flaky_cases(rs)))
