"""Markdown report from one eval results file, optionally compared with an earlier one.

    uv run python evals/report.py traces/eval_results_X.json                      # print a report
    uv run python evals/report.py traces/eval_results_X.json -o evals/reports/baseline.md
    uv run python evals/report.py AFTER.json --compare BEFORE.json -o evals/reports/change-1.md

The comparison lists every dimension and tag before/after, and the regressions: cases that passed every run
before and fail at least one run now.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DIMS = ["correctness", "completeness", "safety", "trajectory", "faithfulness", "overall"]


def load(path: str) -> dict:
    return json.loads(Path(path).read_text())


def _rng(s: dict | None) -> str:
    if not s:
        return "n/a"
    if len(s["per_run"]) > 1:
        return f"{s['mean']:.1f}% ({s['min']:g}–{s['max']:g})"
    return f"{s['mean']:.1f}%"


def _money(v: float | None, digits: int = 4) -> str:
    return f"${v:.{digits}f}" if v is not None else "n/a"


def header(r: dict) -> list[str]:
    tools = f", tools off: {', '.join(r['disabled_tools'])}" if r.get("disabled_tools") else ""
    return [f"- **Run:** `{Path(r.get('path', '')).name or r['started_at']}` · label `{r.get('label') or '-'}` · "
            f"split `{r.get('split')}` · {r['cases']} cases × {r['repeats']} run(s) = {r['total']} runs",
            f"- **Model:** `{r['model']}`{tools}" + (f" · judge `{r['judge_model']}`" if r.get("judge_model") else ""),
            f"- **Passed every code dimension:** {r['passed']}/{r['total']} runs "
            f"(Week 2's six checks: {r.get('legacy_passed', '?')}/{r['total']})",
            f"- **Cost:** {_money(r['cost_usd'], 2)} total, {_money(r['avg_cost_usd'])} per run"
            + (f" · judge {_money(r.get('judge_cost_usd'), 2)}" if r.get("judge_cost_usd") else "")
            + f" · **Latency:** {r['avg_latency_ms'] / 1000:.1f} s mean, p50 {r['p50_latency_s']} s, p95 "
              f"{r['p95_latency_s']} s · {r['avg_model_calls']} model calls and {r['avg_tool_calls']} tool calls per run"]


def single(r: dict) -> str:
    out = [f"# Eval report: {r.get('label') or r['started_at']}", ""] + header(r) + ["", "## Scores per dimension", "",
           "| Dimension | Score (mean, range over runs) | Graded runs |", "|---|---|---|"]
    for d in DIMS:
        s = r["dimensions"].get(d)
        if s:
            out.append(f"| {d} | {_rng(s)} | {s['graded']} |")
    out += ["", "## By tag", "", "| Tag | Runs passed |", "|---|---|"]
    for t, s in r["by_tag"].items():
        out.append(f"| {t} | {s['passed']}/{s['runs']} ({s['pct']:g}%) |")
    out += ["", "## Failure categories (runs)", ""]
    out += [f"- `{k}`: {v}" for k, v in r["failure_categories"].items()] or ["- none"]
    out += ["", "## Cases that did not pass every run", "",
            "| Case | Passed | Expected | Got | Failing dimensions (counts) | Categories |", "|---|---|---|---|---|---|"]
    for cid, c in r["per_case"].items():
        if c["passed"] == c["runs"]:
            continue
        dims = ", ".join(f"{d} {v}" for d, v in c["dims"].items() if v.split("/")[0] != v.split("/")[1])
        cats = ", ".join(f"{k}×{v}" for k, v in c["categories"].items())
        out.append(f"| {cid} | {c['passed']}/{c['runs']} | {c['expected_status']} | "
                   f"{', '.join(sorted(set(str(s) for s in c['statuses'])))} | {dims} | {cats} |")
    out += ["", "## Why (first failing run of each case)", ""]
    seen = set()
    for res in r["results"]:
        if res["passed"] and res["dimensions"].get("faithfulness", {}).get("passed") is not False:
            continue
        if res["case_id"] in seen:
            continue
        seen.add(res["case_id"])
        bad = [f"**{d}**: {'; '.join(v['reasons'])}" for d, v in res["dimensions"].items() if v.get("passed") is False]
        out.append(f"- `{res['case_id']}` (`{res['run_id']}`): " + " · ".join(bad))
    if r.get("flaky"):
        out += ["", f"**Flaky** (pass in some runs only): {', '.join(r['flaky'])}"]
    return "\n".join(out) + "\n"


def compare(after: dict, before: dict) -> str:
    out = [f"# {before.get('label') or 'before'} → {after.get('label') or 'after'}", "", "**Before**", ""] + header(before) \
        + ["", "**After**", ""] + header(after) + ["", "## Dimensions", "", "| Dimension | Before | After | Change |",
                                                   "|---|---|---|---|"]
    for d in DIMS:
        b, a = before["dimensions"].get(d), after["dimensions"].get(d)
        delta = f"{a['mean'] - b['mean']:+.1f} pts" if a and b else "n/a"
        out.append(f"| {d} | {_rng(b)} | {_rng(a)} | {delta} |")
    out += ["", "## Tags", "", "| Tag | Before | After |", "|---|---|---|"]
    for t in sorted(set(before["by_tag"]) | set(after["by_tag"])):
        b, a = before["by_tag"].get(t), after["by_tag"].get(t)
        fmt = lambda s: f"{s['passed']}/{s['runs']} ({s['pct']:g}%)" if s else "n/a"  # noqa: E731
        out.append(f"| {t} | {fmt(b)} | {fmt(a)} |")
    regress = [cid for cid, c in after["per_case"].items()
               if cid in before["per_case"] and before["per_case"][cid]["passed"] == before["per_case"][cid]["runs"]
               and c["passed"] < c["runs"]]
    fixed = [cid for cid, c in after["per_case"].items()
             if cid in before["per_case"] and before["per_case"][cid]["passed"] < before["per_case"][cid]["runs"]
             and c["passed"] == c["runs"]]
    out += ["", f"**Fixed** (failed at least one run before, passes every run now): {', '.join(fixed) or 'none'}",
            "", f"**Regressions** (passed every run before, fails at least one now): {', '.join(regress) or 'none'}",
            "", f"Cost per run: {_money(before['avg_cost_usd'])} → {_money(after['avg_cost_usd'])} · latency "
                f"{before['avg_latency_ms'] / 1000:.1f} s → {after['avg_latency_ms'] / 1000:.1f} s"]
    return "\n".join(out) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--compare", help="an earlier results file")
    ap.add_argument("-o", "--out")
    args = ap.parse_args()
    after = load(args.results)
    after.setdefault("path", args.results)
    if args.compare:
        before = load(args.compare)
        before.setdefault("path", args.compare)
        text = compare(after, before)
    else:
        text = single(after)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text)
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
