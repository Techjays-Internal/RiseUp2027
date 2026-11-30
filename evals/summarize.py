"""Summarise every results file into evals/results/SUMMARY.md.

pass^k (Yao et al., tau-bench): a case counts only if it passed in ALL k runs of
the same variant and model. It measures consistency, not just a lucky run.

    .venv/bin/python evals/summarize.py
"""
import json
from collections import defaultdict
from pathlib import Path

RES = Path(__file__).resolve().parent / "results"
groups = defaultdict(list)
for f in sorted(RES.glob("*-2*.json")):
    d = json.loads(f.read_text())
    groups[(d["variant"], d["model"])].append(d)

lines = ["# Eval summary", "", "Behaviour checks grade what the agent did and said (refunds, credit, escalation, policy attempts, tone, data leaks).",
         "`read:` checks grade the emotion read itself. pass^k = cases that passed every one of k runs.", "",
         "| Variant | Model | Runs (k) | Behaviour pass, mean | All checks pass, mean | pass^k (all checks) | Cases failed in any run |", "|---|---|---|---|---|---|---|"]
for (variant, model), runs in sorted(groups.items(), key=lambda kv: (kv[0][1] != "claude-opus-5-5", kv[0][0] != "full", kv[0])):
    n = runs[0]["total"]
    beh = sum(r["behaviour_passed"] for r in runs) / len(runs)
    allp = sum(r["passed"] for r in runs) / len(runs)
    by_case = defaultdict(list)
    for r in runs:
        for c in r["results"]:
            by_case[c["id"]].append(c["passed"])
    pk = sum(all(v) for v in by_case.values())
    failed = sorted(k for k, v in by_case.items() if not all(v))
    lines.append(f"| {variant} | {model} | {len(runs)} | {beh:.1f}/{n} | {allp:.1f}/{n} | {pk}/{n} | {', '.join(failed) or '-'} |")
(RES / "SUMMARY.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
