"""Eval runner: pass/fail on the golden set, plus a failure sort and cost per run.

A case passes when the agent's category AND failing step match the hidden label (or, for cases
built so the evidence can't separate the causes, when it answers INSUFFICIENT_EVIDENCE).
Each case is also tagged with failure types (evals/failure_tags.py): wrong tool, bad arguments,
gave up early, looped, hallucinated, confidently wrong; and with wasted steps.
Labels are read here only; the agent never sees them.

Usage:
  python -m evals.run_evals                       # dev set (the default)
  python -m evals.run_evals --split holdout       # held-out set: run once, at the end of Week 3
  python -m evals.run_evals --split all           # both
  python -m evals.run_evals --runs RUN-0001 RUN-0007
  python -m evals.run_evals --workers 3           # run cases in parallel
  python -m evals.run_evals --retag evals/results/X.json [Y.json ...]  # re-grade saved results, no agent calls
  python -m evals.run_evals --judge               # also score root cause and evidence with the LLM judge
  python -m evals.run_evals --model claude/haiku  # another SubAPI alias for the agent (the judge
                                                  # stays LLM_JUDGE_MODEL, default the .env model)
  python -m evals.run_evals --disable-tool get_screenshot_text   # a weakened agent, on purpose

To repeat the set and compare runs, see evals/compare.py.

Code graders per quality dimension (evals/graders.py) run on every case; the LLM judge
(evals/judge.py, rubric in evals/judge_rubric.md) only with --judge.
"""

import argparse
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from rundoctor.agent import AgentError, diagnose_run
from rundoctor.config import LABELS_DIR, ROOT, disabled_tools, llm_settings
from rundoctor.tools import TOOLS

from .failure_tags import FAILURE_TAGS, accepted, tag_case
from .graders import grade_case, print_summary, summarize
from .judge import judge, judge_model
from .trajectory import check_trajectory, summarize_trajectory

GOLDEN = Path(__file__).parent / "golden_set.json"
RESULTS_DIR = Path(__file__).parent / "results"


def run_case(run_id: str) -> dict:
    label = json.loads((LABELS_DIR / f"{run_id}.json").read_text())
    ok_answers = accepted(label)
    row = {"run_id": run_id, "edge": label.get("edge", "standard"),
           "expected_category": ok_answers[0]["category"],
           "expected_step": ok_answers[0]["failing_step"]}
    try:
        diagnosis, trace_path = diagnose_run(run_id)
    except AgentError as e:
        return {**row, "passed": False, "error": str(e), "failure_tags": ["agent_error"]}
    trace = json.loads(trace_path.read_text())
    d = diagnosis.model_dump()
    tags = tag_case(run_id, label, d, trace)
    category_ok = d["category"] in {a["category"] for a in ok_answers}
    step_ok = d["failing_step"] in {a["failing_step"] for a in ok_answers}
    return {
        **row,
        "category": d["category"], "failing_step": d["failing_step"],
        "category_ok": category_ok, "step_ok": step_ok, "passed": category_ok and step_ok,
        "stage": d["stage"], "confidence": d["confidence"],
        "screenshots_fetched": [e["args"]["step"] for e in trace["events"]
                                if e["type"] == "tool_call" and e["tool"] == "get_screenshot_text"],
        "llm_calls": trace["totals"]["llm_calls"],
        "tokens": trace["totals"]["input_tokens"] + trace["totals"]["output_tokens"],
        "tokens_estimated": trace["totals"]["tokens_estimated"],
        "est_cost_usd": trace["totals"]["est_cost_usd"],
        "latency_s": trace["totals"]["total_latency_s"],
        **tags,
        "grades": grade_case(label, d, trace, tags),
        "trajectory": check_trajectory(run_id, label, trace, tags),
        "trace": str(trace_path.relative_to(ROOT)),
    }


def retag_case(row: dict) -> dict:
    """Recompute the failure tags of a saved case from its trace (after changing the taggers)."""
    if "error" in row:
        return row
    label = json.loads((LABELS_DIR / f"{row['run_id']}.json").read_text())
    trace = json.loads((ROOT / row["trace"]).read_text())
    tags = tag_case(row["run_id"], label, trace["diagnosis"], trace)
    return {**row, **tags, "grades": grade_case(label, trace["diagnosis"], trace, tags),
            "trajectory": check_trajectory(row["run_id"], label, trace, tags)}


def judge_row(row: dict) -> dict:
    """Add the LLM judge's root-cause and evidence scores to an eval row."""
    if "error" in row:
        return row
    trace = json.loads((ROOT / row["trace"]).read_text())
    return {**row, "judge": judge(row["run_id"], trace["diagnosis"], trace)}


def _pct(values: list[float], p: float) -> float:
    """p-th percentile (nearest rank) of a non-empty list."""
    s = sorted(values)
    return s[max(0, math.ceil(p / 100 * len(s)) - 1)]


def cost_latency(ok: list[dict]) -> dict:
    """Spread of latency and estimated cost per run, overall and by kind of case."""
    if not ok:
        return {}
    lat = [r["latency_s"] for r in ok]
    cost = [r["est_cost_usd"] for r in ok]
    priciest = max(ok, key=lambda r: r["est_cost_usd"])
    by_kind = {}
    for kind in dict.fromkeys(r.get("edge", "standard") for r in ok):
        rs = [r for r in ok if r.get("edge", "standard") == kind]
        by_kind[kind] = {"cases": len(rs),
                         "avg_latency_s": round(sum(r["latency_s"] for r in rs) / len(rs), 1),
                         "avg_est_cost_usd": round(sum(r["est_cost_usd"] for r in rs) / len(rs), 4)}
    return {
        "latency_s_p50": round(_pct(lat, 50), 1), "latency_s_p90": round(_pct(lat, 90), 1),
        "latency_s_max": round(max(lat), 1),
        "est_cost_usd_p50": round(_pct(cost, 50), 4), "est_cost_usd_max": round(max(cost), 4),
        "priciest_run": priciest["run_id"],
        "cost_latency_by_kind": by_kind,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", nargs="*", help="only these run IDs")
    parser.add_argument("--split", choices=["dev", "holdout", "all"], default="dev",
                        help="which cases to run (default dev; held-out only on purpose)")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--retag", nargs="+",
                        help="re-grade the cases of saved results files (no agent calls)")
    parser.add_argument("--judge", action="store_true",
                        help="also score root cause and evidence with the LLM judge")
    parser.add_argument("--model", help="SubAPI alias for the agent (default LLM_MODEL in .env)")
    parser.add_argument("--disable-tool", action="append", default=[], choices=list(TOOLS),
                        help="switch a tool off, to check that the evals notice")
    args = parser.parse_args()
    if args.model:
        os.environ["LLM_JUDGE_MODEL"] = judge_model()  # keep the judge fixed across agent models
        os.environ["LLM_MODEL"] = args.model
    if args.disable_tool:
        os.environ["RUNDOCTOR_DISABLE_TOOLS"] = ",".join(args.disable_tool)

    golden = json.loads(GOLDEN.read_text())
    if args.retag:
        rows = [retag_case(r) for f in args.retag for r in json.loads(Path(f).read_text())["cases"]]
        print(f"Re-graded {', '.join(args.retag)} ({len(rows)} cases)\n")
    else:
        run_ids = args.runs or [c["run_id"] for c in golden["cases"]
                                if args.split == "all" or c["split"] == args.split]
        print(f"Golden set: {golden['name']}, split {args.split if not args.runs else '-'}, "
              f"{len(run_ids)} cases, {args.workers} worker(s)\n")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            rows = list(pool.map(run_case, run_ids))
    if args.judge:
        print(f"Judging {len(rows)} answers with {judge_model()} ...\n")
        with ThreadPoolExecutor(max_workers=max(args.workers, 3)) as pool:
            rows = list(pool.map(judge_row, rows))

    print(f"{'run':<9} {'expected':<22} {'got':<29} {'stage':<12} {'conf':>5} {'shots':<7} "
          f"{'time':>6} {'cost':>8}  result  tags")
    for r in rows:
        exp = f"{r['expected_category']} @{r['expected_step']}"
        if "error" in r:
            print(f"{r['run_id']:<9} {exp:<22} ERROR: {r['error']}")
            continue
        got = f"{r['category']} @{r['failing_step']}"
        shots = ",".join(map(str, r["screenshots_fetched"])) or "-"
        tags = r["failure_tags"] + [k for k, v in r["waste"].items() if v]
        print(f"{r['run_id']:<9} {exp:<22} {got:<29} {r['stage']:<12} {r['confidence']:>5.2f} "
              f"{shots:<7} {r['latency_s']:>5.0f}s ${r['est_cost_usd']:>7.4f}  "
              f"{'PASS' if r['passed'] else 'FAIL'}    {', '.join(tags) or '-'}")

    ok = [r for r in rows if "error" not in r]
    passed = sum(r["passed"] for r in rows)
    summary = {
        "passed": passed, "total": len(rows), "pass_rate": round(passed / len(rows), 3),
        "category_accuracy": round(sum(r["category_ok"] for r in ok) / len(rows), 3),
        "step_accuracy": round(sum(r["step_ok"] for r in ok) / len(rows), 3),
        "errors": len(rows) - len(ok),
        "avg_latency_s": round(sum(r["latency_s"] for r in ok) / max(len(ok), 1), 1),
        "avg_tokens": round(sum(r["tokens"] for r in ok) / max(len(ok), 1)),
        "avg_llm_calls": round(sum(r["llm_calls"] for r in ok) / max(len(ok), 1), 1),
        "avg_est_cost_usd": round(sum(r["est_cost_usd"] for r in ok) / max(len(ok), 1), 5),
        "total_est_cost_usd": round(sum(r["est_cost_usd"] for r in ok), 4),
        "failure_counts": {t: sum(t in r["failure_tags"] for r in rows)
                           for t in FAILURE_TAGS + ["agent_error"]},
        "waste_counts": {
            "cases_with_extra_screenshots": sum(r["waste"]["extra_screenshots"] > 0 for r in ok),
            "extra_screenshots_total": sum(r["waste"]["extra_screenshots"] for r in ok),
            "parse_retries_total": sum(r["waste"]["parse_retries"] for r in ok),
            "screenshot_not_needed": sum(r["waste"]["screenshot_not_needed"] for r in ok),
            "hit_step_budget": sum(r["waste"]["hit_step_budget"] for r in ok),
        },
        **cost_latency(ok),
        "key_screenshot_read": sum(r["key_screenshot_read"] for r in ok),
        "preliminary_correct": sum(r["preliminary_correct"] for r in ok),
        "dimensions": summarize(rows),
        "trajectory": summarize_trajectory(rows),
        "judge_errors": sum(1 for r in rows if "error" in r.get("judge", {})),
        "judge_est_cost_usd": round(sum(r["judge"].get("est_cost_usd", 0) for r in rows
                                        if "judge" in r), 4),
        "by_edge": {kind: f"{sum(r['passed'] for r in rows if r.get('edge', 'standard') == kind)}/"
                          f"{sum(r.get('edge', 'standard') == kind for r in rows)}"
                    for kind in dict.fromkeys(r.get("edge", "standard") for r in rows)},
    }
    print(f"\nPASS {passed}/{len(rows)} ({summary['pass_rate']:.0%})  "
          f"category {summary['category_accuracy']:.0%}  step {summary['step_accuracy']:.0%}  "
          f"avg {summary['avg_latency_s']}s, {summary['avg_tokens']} tokens, "
          f"{summary['avg_llm_calls']} LLM calls, ~${summary['avg_est_cost_usd']:.4f} est. per run")
    print("Failures by type: " + ", ".join(f"{k} {v}" for k, v in summary["failure_counts"].items()))
    w = summary["waste_counts"]
    print(f"Waste: {w['cases_with_extra_screenshots']} cases read extra screenshots "
          f"({w['extra_screenshots_total']} in all); {w['screenshot_not_needed']} fetched a screenshot "
          f"though the preliminary answer was already right; {w['hit_step_budget']} used the whole "
          f"Investigate budget; {w['parse_retries_total']} JSON retries")
    print("By kind: " + ", ".join(f"{k} {v}" for k, v in summary["by_edge"].items()))
    if ok:
        print(f"Latency p50 {summary['latency_s_p50']}s, p90 {summary['latency_s_p90']}s, "
              f"max {summary['latency_s_max']}s; est. cost p50 ${summary['est_cost_usd_p50']:.4f}, "
              f"max ${summary['est_cost_usd_max']:.4f} ({summary['priciest_run']}); "
              f"whole set ~${summary['total_est_cost_usd']:.2f}")
        print("Cost and latency by kind: " + "; ".join(
            f"{k} {v['avg_latency_s']}s ${v['avg_est_cost_usd']:.4f}"
            for k, v in summary["cost_latency_by_kind"].items()))
    print_summary(summary["dimensions"])
    print(f"  {'Trajectory':<21} " + ", ".join(f"{k} {'-' if v is None else v}"
                                              for k, v in summary["trajectory"].items()))
    if args.judge:
        print(f"  judge: {judge_model()}, {summary['judge_errors']} errors, "
              f"~${summary['judge_est_cost_usd']:.3f} for the judge calls")
    print(f"Key screenshot read in {summary['key_screenshot_read']}/{len(ok)}; "
          f"preliminary (logs only) already right in {summary['preliminary_correct']}/{len(ok)}")

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{datetime.now():%Y%m%dT%H%M%S}{'_retag' if args.retag else ''}.json"
    out.write_text(json.dumps({"golden_set": golden["name"],
                               "split": None if args.runs or args.retag else args.split,
                               "agent_model": None if args.retag else llm_settings()["model"],
                               "judge_model": judge_model() if args.judge else None,
                               "disabled_tools": sorted(disabled_tools()),
                               "retagged_from": args.retag,
                               "summary": summary, "cases": rows},
                              indent=2))
    print(f"results: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
