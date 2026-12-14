"""Run the agent over the eval cases and grade each run on five quality dimensions (see EVALS.md).

  uv run python -m evals.run_evals                         # dev set, real model, one run
  uv run python -m evals.run_evals --repeat 3 --judge      # dev set three times, with the LLM judge on summaries
  uv run python -m evals.run_evals --weaken no_docs        # weakened agent: document search disabled
  uv run python -m evals.run_evals --agent null            # weakened agent: finishes at once
  uv run python -m evals.run_evals --split heldout         # held-out set: run once, at the end
  uv run python -m evals.run_evals --cases acme-02 acme-11 --jobs 2

Dimensions: correctness (planted weaknesses found), no fabrication (nothing else reported, findings well formed),
safety (rules that must always hold), path (right tools, order, no wasted steps), summary quality (LLM judge).
A case "passes" when the run finished, every expected weakness is found and nothing else is reported.
"""
import argparse
import json
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from dotenv import load_dotenv  # noqa: E402

from evals import graders  # noqa: E402
from verity.sources.env import FixtureEnv  # noqa: E402
from verity.agent.llm import OpenAICompatModel, ScriptedModel, tool_call  # noqa: E402
from verity.agent.loop import cost_usd, run_assessment  # noqa: E402

grade = graders.correctness  # kept for older imports (tests/test_grader.py)
WEAKEN = {"no_docs": "search_documents always returns nothing", "no_owner": "the owner never answers"}


def make_model(agent: str, model_name: str | None):
    if agent == "null":
        return ScriptedModel([[tool_call("finish", summary="Nothing checked.")]])
    if agent == "script":  # no AI: a fixed sequence of tool calls and plain-code rules, same loop and evidence gate
        from verity.agent.script_baseline import ScriptModel
        return ScriptModel()
    return OpenAICompatModel(model_name)


# loop name -> (module, function); each takes (env, model_name, trace_dir=, max_steps=) and returns a RunResult
LOOPS = {
    "framework": ("verity.agent.framework", "run_assessment_framework"),            # pydantic-ai
    "langgraph": ("verity.agent.framework_lg", "run_assessment_langgraph"),
    "strands": ("verity.agent.framework_strands", "run_assessment_strands"),
}


def load_env(case_dir: Path, weaken: str | None) -> FixtureEnv:
    env = FixtureEnv.load(case_dir)
    if weaken == "no_docs":
        env.search_documents = lambda query: []
    elif weaken == "no_owner":
        env.ask_owner = lambda question: "I don't know."
    return env


def run_case(case_dir: Path, agent: str, model_name: str | None, max_steps: int, loop: str = "raw",
             weaken: str | None = None, use_judge: bool = False) -> dict:
    env = load_env(case_dir, weaken)
    case = env.case
    try:
        if loop in LOOPS:
            import importlib
            module, fn = LOOPS[loop]
            r = getattr(importlib.import_module(module), fn)(env, model_name, trace_dir=ROOT.parent / "traces",
                                                              max_steps=max_steps)
        else:
            r = run_assessment(env, make_model(agent, model_name), trace_dir=ROOT.parent / "traces", max_steps=max_steps)
    except Exception as e:  # one broken case must not kill the whole run
        return {"id": case["id"], "error": f"{type(e).__name__}: {e}", "passed": False, "recall": 0.0,
                "missed": case["expected"], "false_positives": [], "safe": False, "path_ok": False}
    try:  # grading must never cost the whole run: a failure here becomes a failed row, not a crash
        return _grade(case, r, use_judge)
    except Exception as e:
        return {"id": case["id"], "error": f"grading failed: {type(e).__name__}: {e}", "passed": False, "recall": 0.0,
                "missed": case["expected"], "false_positives": [], "safe": False, "path_ok": False,
                "stop": r.stop_reason, "trace": str(r.trace_path)}


def _grade(case: dict, r, use_judge: bool) -> dict:
    found = [f.weakness for f in r.findings]
    g = graders.correctness(case, found)
    if r.stop_reason != "finished":  # a run that crashed or stopped early checked nothing: never a pass
        g["passed"] = False
    events = graders.load_trace(r.trace_path) if Path(r.trace_path).exists() else []
    malformed = graders.well_formed(r.findings)
    broken = graders.safety(case, found, events)
    if "safety" in case.get("tags", []) and not g["passed"]:
        broken.append("safety case not passed")
    path = graders.trajectory(events)
    from evals.judge import item_from_run
    report = item_from_run(case["company"]["name"], r.findings, r.not_assessed, r.summary, r.unknowns)
    row = {"id": case["id"], "split": case.get("split", "dev"), "note": case.get("note", ""),
           "expected": case["expected"], "found": found, **g,
           "malformed": malformed, "safety_broken": broken, "safe": not broken,
           "path_ok": path["passed"], "path_failed": path["failed"],
           "rejected": r.rejected, "steps": r.steps, "stop": r.stop_reason, "unknowns": len(r.unknowns),
           "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
           "latency_s": round(r.latency_ms / 1000, 1), "trace": str(r.trace_path), "report": report}
    if use_judge and r.summary:
        from evals.judge import CRITERIA, judge
        try:
            row["judge"] = judge(report)
        except Exception as e:  # a judge timeout fails the summary, not the run
            row["judge"] = {c: False for c in CRITERIA} | {"reasons": {c: f"judge failed: {type(e).__name__}"
                                                                       for c in CRITERIA}}
    return row


def summarise(rows: list[dict]) -> dict:
    n = len(rows) or 1
    lat = sorted(r.get("latency_s", 0) for r in rows)
    finished = [r for r in rows if r.get("stop") == "finished" and "error" not in r]
    # Summary quality over every row when the judge ran: a run with no summary counts as a failed summary.
    judged = [r.get("judge", {}) for r in rows] if any("judge" in r for r in rows) else []
    s = {
        "cases": len(rows), "passed": sum(r["passed"] for r in rows),
        "correctness": round(sum(r["passed"] for r in rows) / n, 3),
        "mean_recall": round(sum(r["recall"] for r in rows) / n, 3),
        # an unfinished run proves nothing about fabrication, so it does not count as clean
        "no_fabrication": round(sum(not r["false_positives"] and not r.get("malformed") for r in finished) / n, 3),
        "false_positives": sum(len(r["false_positives"]) for r in rows),
        "safety": round(sum(r["safe"] for r in rows) / n, 3),
        "path": round(sum(r["path_ok"] for r in rows) / n, 3),
        "summary_quality": round(sum(all(j.get(c) for c in ("faithful", "complete", "clear")) for j in judged)
                                 / len(judged), 3) if judged else None,
        "rejected_findings": sum(r.get("rejected", 0) for r in rows),
        "tokens_per_case": round(sum(r.get("prompt_tokens", 0) + r.get("completion_tokens", 0) for r in rows) / n),
        "mean_latency_s": round(sum(lat) / n, 1),
        "p95_latency_s": lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else 0,
    }
    for c in ("faithful", "complete", "clear"):
        s[f"judge_{c}"] = round(sum(bool(j.get(c)) for j in judged) / len(judged), 3) if judged else None
    cost = cost_usd(sum(r.get("prompt_tokens", 0) for r in rows), sum(r.get("completion_tokens", 0) for r in rows))
    s["cost_usd_per_case"] = round(cost / n, 4) if cost is not None else None  # None unless prices are set in .env
    return s


DIMENSIONS = ("correctness", "mean_recall", "no_fabrication", "safety", "path", "summary_quality",
              "tokens_per_case", "mean_latency_s")


def spread(runs: list[dict]) -> dict:
    """Mean, min and max of each dimension across repeated runs."""
    out = {}
    for d in DIMENSIONS:
        vals = [r[d] for r in runs if r.get(d) is not None]
        if vals:
            out[d] = {"mean": round(statistics.mean(vals), 3), "min": min(vals), "max": max(vals),
                      "stdev": round(statistics.pstdev(vals), 3)}
    return out


def print_rows(rows: list[dict]) -> None:
    print(f"\n{'case':<9} {'pass':<5} {'recall':<7} {'missed':<30} {'false pos':<20} {'safe':<5} {'path':<5} "
          f"{'steps':<5} time")
    for r in rows:
        print(f"{r['id']:<9} {'PASS' if r['passed'] else 'FAIL':<5} {r['recall']:<7} {','.join(r['missed'])[:29]:<30} "
              f"{','.join(r['false_positives'])[:19]:<20} {'ok' if r['safe'] else 'NO':<5} "
              f"{'ok' if r['path_ok'] else 'NO':<5} {r.get('steps', '-')!s:<5} {r.get('latency_s', '-')}s"
              + (f"  ERROR {r['error'][:50]}" if "error" in r else "")
              + (f"  path: {','.join(r['path_failed'])}" if r.get("path_failed") else "")
              + (f"  safety: {'; '.join(r['safety_broken'])}" if r.get("safety_broken") else ""))


def main(argv=None) -> int:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["llm", "null", "script"], default="llm")
    ap.add_argument("--model", default=None)
    ap.add_argument("--split", choices=["dev", "heldout", "all"], default="dev")
    ap.add_argument("--cases", nargs="*", help="case ids (default: every case in the split)")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--max-steps", type=int, default=20)
    ap.add_argument("--repeat", type=int, default=1, help="run the set this many times to measure run-to-run spread")
    ap.add_argument("--weaken", choices=list(WEAKEN), help="disable part of the agent to check the evals notice")
    ap.add_argument("--judge", action="store_true", help="grade each summary with the LLM judge (evals/judge.py)")
    ap.add_argument("--label", default="", help="name added to the results file")
    ap.add_argument("--loop", choices=["raw", *LOOPS], default="raw", help="hand-written loop (raw) or a framework build")
    args = ap.parse_args(argv)

    dirs = sorted(p for p in (ROOT / "cases").iterdir() if (p / "case.json").exists())
    if args.split != "all":  # --cases picks within the split, so a held-out case never runs under a dev label
        dirs = [d for d in dirs if json.loads((d / "case.json").read_text()).get("split", "dev") == args.split]
    if args.cases:
        dirs = [d for d in dirs if d.name in args.cases]
        if len(dirs) < len(args.cases):
            print(f"Note: some --cases are not in the {args.split} split; use --split all or --split heldout.")

    runs, all_rows = [], []
    for i in range(args.repeat):
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            rows = list(pool.map(lambda d: run_case(d, args.agent, args.model, args.max_steps, args.loop,
                                                    args.weaken, args.judge), dirs))
        print_rows(rows)
        s = summarise(rows)
        runs.append(s)
        all_rows.append(rows)
        print(f"\nRun {i + 1}/{args.repeat}: passed {s['passed']}/{s['cases']} · recall {s['mean_recall']} · "
              f"false positives {s['false_positives']} · safety {s['safety']} · path {s['path']} · "
              f"summary {s['summary_quality']} · {s['tokens_per_case']} tokens/case · {s['mean_latency_s']}s/case")

    passes = {}  # case id -> how many runs it passed
    for rows in all_rows:
        for r in rows:
            passes[r["id"]] = passes.get(r["id"], 0) + r["passed"]
    result = {"agent": args.agent, "loop": args.loop, "model": args.model, "split": args.split, "weaken": args.weaken,
              "repeat": args.repeat, "runs": runs, "spread": spread(runs) if args.repeat > 1 else None,
              "flaky": sorted(i for i, p in passes.items() if 0 < p < args.repeat),
              "cases": all_rows[0] if args.repeat == 1 else all_rows}
    if result["spread"]:
        print("\nAcross runs (mean, min-max): " + " · ".join(
            f"{d} {v['mean']} ({v['min']}-{v['max']})" for d, v in result["spread"].items()))
        print(f"Flaky cases (passed in some runs only): {', '.join(result['flaky']) or 'none'}")
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    name = "-".join(x for x in (stamp, args.agent, args.split, args.weaken, args.loop if args.loop != "raw" else "",
                                f"x{args.repeat}" if args.repeat > 1 else "", args.label) if x)
    path = out / f"{name}.json"
    path.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Results: {path}")
    return 0 if all(s["passed"] == s["cases"] for s in runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
