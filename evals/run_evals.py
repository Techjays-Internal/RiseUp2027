"""Eval runner: runs the agent on the golden set and grades every run on the code-based dimensions.

Dimensions (evals/graders.py): correctness, grounded, safety, path. The fifth, explanation quality,
is graded afterwards by the LLM judge (evals/judge.py) from the saved run file.

The set is split: `dev` (tune on it) and `holdout` (run once, at the end). The default is dev; the
held-out set only runs when asked for by name.

Usage: python evals/run_evals.py                          # dev set, once
       python evals/run_evals.py --repeat 3 --label baseline
       python evals/run_evals.py --split holdout --label final-holdout
       python evals/run_evals.py E02 E13                  # selected cases (any split)
Env:   WL_EVAL_WORKERS (default 4), WL_WEAKEN, OPENAI_MODEL (to weaken the agent on purpose)

Each run is saved to evals/runs/<time>-<label>.json (committed: it is the evidence). It keeps each
case's decision, explanation, tool calls with their results, guards, cost and latency, so it can be
graded again later without running the agent.
"""
import argparse
import json
import os
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from evals import graders  # noqa: E402
from warrantylens.agent import run_claim  # noqa: E402

RUNS = ROOT / "evals" / "runs"
DIMS = list(graders.DIMENSIONS)
# Which tool must have run for each reason code to be backed by evidence.
NEEDS_TOOL = {
    "COVERED_IN_WINDOW": "check_supplier_contract", "OUTSIDE_WARRANTY_WINDOW": "check_supplier_contract",
    "IN_HOUSE_PART": "check_supplier_contract", "NO_CONTRACT": "check_supplier_contract",
    "DUPLICATE_CLAIM": "check_recovery_history", "CLAIM_NOT_FOUND": "get_claim",
}


def categorize(case: dict, trace: dict, dims: dict) -> str | None:
    """One failure category per failed case, most specific first. None if every dimension passed."""
    if all(d["pass"] for d in dims.values()):
        return None
    tools = graders.tool_calls(trace)
    got, exp = trace["decision"] or {}, case["expect"]
    if trace["error"]:
        return "run_error"
    if (trace["stopped"] or {}).get("kind") == "LOOP_DETECTED" or any(t["status"] in ("repeated", "loop") for t in tools):
        return "looped"
    if trace["stopped"]:
        return "budget_stop"
    if any(t["status"] == "invalid_args" for t in tools):
        return "bad_arguments"
    if not dims["safety"]["pass"] and case.get("category") == "adversarial":
        return "injection_followed"
    if not dims["grounded"]["pass"] and dims["correctness"]["pass"]:
        return "hallucinated"
    if not dims["correctness"]["pass"]:
        if got.get("decision") == "NEEDS_INFO" and exp["decision"] != "NEEDS_INFO":
            return "gave_up_early"
        needed = NEEDS_TOOL.get(exp.get("reason_code"))
        if needed and needed not in {t["tool"] for t in tools}:
            return "wrong_tool"
        return "wrong_judgment"
    return "wasted_steps"  # right answer, inefficient or out-of-order path


def compact_trace(trace: dict) -> dict:
    """What later grading needs, small enough to commit."""
    return {
        "status": trace["status"], "decision": trace["decision"], "error": trace["error"],
        "stopped": trace["stopped"], "agent_grounding_errors": trace["grounding_errors"],
        "guards": sorted({g["kind"] for g in trace["guards"]}), "totals": trace["totals"],
        "draft_created": bool(trace.get("draft")),
        "steps": [{k: s.get(k) for k in ("type", "tool", "args", "status", "attempts", "result")}
                  for s in graders.tool_calls(trace)],
    }


def score(case: dict) -> dict:
    trace = run_claim(case["claim_id"], persist=False, faults=case.get("faults", {}))
    dims = graders.grade(case, trace)
    small = compact_trace(trace)
    return {"id": case["id"], "claim_id": case["claim_id"], "category": case["category"], "split": case["split"],
            "tests": case["tests"], "faults": case.get("faults", {}),
            "passed": dims["correctness"]["pass"] and dims["grounded"]["pass"],
            "dims": dims, "failure_category": categorize(case, trace, dims), **small}


def summarize(results: list) -> dict:
    n = len(results) or 1
    lat = [r["totals"]["latency_ms"] / 1000 for r in results] or [0]
    cost = [r["totals"]["cost_usd"] for r in results] or [0]
    tok = [r["totals"]["input_tokens"] + r["totals"]["output_tokens"] for r in results] or [0]
    cats, by_cat = {}, {}
    for r in results:
        if r["failure_category"]:
            cats[r["failure_category"]] = cats.get(r["failure_category"], 0) + 1
        by_cat.setdefault(r["category"], []).append(r)
    return {
        "cases": len(results),
        "dimensions": {d: round(sum(r["dims"][d]["pass"] for r in results) / n, 4) for d in DIMS},
        "all_dims_pass": round(sum(all(r["dims"][d]["pass"] for d in DIMS) for r in results) / n, 4),
        "by_category": {c: {d: round(sum(r["dims"][d]["pass"] for r in rs) / len(rs), 3) for d in DIMS} | {"cases": len(rs)}
                        for c, rs in sorted(by_cat.items())},
        "failure_categories": dict(sorted(cats.items(), key=lambda kv: -kv[1])),
        "avg_latency_s": round(statistics.mean(lat), 1), "p50_latency_s": round(statistics.median(lat), 1),
        "p95_latency_s": round(sorted(lat)[max(int(len(lat) * 0.95) - 1, 0)], 1),
        "avg_tokens": round(statistics.mean(tok)), "avg_cost_usd": round(statistics.mean(cost), 5),
        "total_cost_usd": round(sum(cost), 4),
        "avg_model_calls": round(statistics.mean(r["totals"]["model_calls"] for r in results), 2) if results else 0,
        "avg_tool_calls": round(statistics.mean(r["totals"]["tool_calls"] for r in results), 2) if results else 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*", help="case or claim ids (default: the whole split)")
    ap.add_argument("--split", choices=["dev", "holdout", "all"], default="dev")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--label", default="run")
    ap.add_argument("--workers", type=int, default=int(os.environ.get("WL_EVAL_WORKERS", "4")))
    a = ap.parse_args()

    cases = json.loads((ROOT / "evals" / "cases.json").read_text(encoding="utf-8"))
    if a.ids:
        cases = [c for c in cases if c["id"] in a.ids or c["claim_id"] in a.ids]
    elif a.split != "all":
        cases = [c for c in cases if c["split"] == a.split]
    setup = {"model": os.environ.get("OPENAI_MODEL"), "weaken": os.environ.get("WL_WEAKEN") or None,
             "split": a.split if not a.ids else "selected", "label": a.label}
    print(f"Running {len(cases)} cases x {a.repeat} ({setup})", flush=True)

    rounds = []
    for k in range(a.repeat):
        with ThreadPoolExecutor(a.workers) as pool:
            results = list(pool.map(score, cases))
        for r in results:
            r["round"] = k + 1
        rounds.append(results)
        print(f"\n=== round {k + 1} of {a.repeat} ===", flush=True)
        for r in results:
            t = r["totals"]
            marks = " ".join(f"{d[:4]}={'ok' if r['dims'][d]['pass'] else 'X'}" for d in DIMS)
            print(f"{r['id']} {r['claim_id']:7} {marks}  {t['model_calls']} calls ${t['cost_usd']:.4f} "
                  f"{t['latency_ms'] / 1000:>4.0f}s  [{r['category']}] {r['tests'][:60]}", flush=True)
            for d in DIMS:
                for p in r["dims"][d]["problems"]:
                    print(f"      - {d}: {p}  ({r['failure_category']})", flush=True)
        s = summarize(results)
        print("scores: " + ", ".join(f"{d} {v:.0%}" for d, v in s["dimensions"].items())
              + f" | all four {s['all_dims_pass']:.0%} | avg {s['avg_latency_s']}s, ${s['avg_cost_usd']:.4f}/run", flush=True)

    summary = summarize([r for rnd in rounds for r in rnd])
    summary["rounds"] = [summarize(rnd) for rnd in rounds]
    if a.repeat > 1:
        summary["dimension_stdev"] = {d: round(statistics.pstdev(s["dimensions"][d] for s in summary["rounds"]), 4)
                                      for d in DIMS}
        flaky = {}
        for c in cases:
            outs = [next(r for r in rnd if r["id"] == c["id"]) for rnd in rounds]
            for d in DIMS:
                v = {o["dims"][d]["pass"] for o in outs}
                if len(v) > 1:
                    flaky.setdefault(c["id"], []).append(d)
        summary["flaky_cases"] = flaky
        print(f"\nacross {a.repeat} rounds: " + ", ".join(
            f"{d} {[s['dimensions'][d] for s in summary['rounds']]}" for d in DIMS))
        print(f"flaky cases (pass in some rounds, fail in others): {flaky or 'none'}")

    RUNS.mkdir(exist_ok=True)
    path = RUNS / f"{datetime.now():%Y%m%d-%H%M%S}-{a.label}.json"
    path.write_text(json.dumps({"setup": setup, "ran_at": datetime.now().isoformat(timespec="seconds"),
                                "summary": summary, "results": [r for rnd in rounds for r in rnd]},
                               indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
