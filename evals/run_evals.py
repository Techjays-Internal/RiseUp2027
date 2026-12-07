"""Run the agent over every eval case and grade it with plain code.

  uv run python evals/run_evals.py                 # real model via OPENAI_BASE_URL / VERITY_MODEL
  uv run python evals/run_evals.py --agent null    # weakened agent: finishes at once (proves the grader can fail)
  uv run python evals/run_evals.py --cases acme-02 acme-11 --jobs 2

A case passes when every expected weakness is found and nothing outside expected+optional is reported.
Evidence is verified inside the agent (record_finding rejects unsupported quotes), and rejections are counted here.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from dotenv import load_dotenv  # noqa: E402

from verity.sources.env import FixtureEnv  # noqa: E402
from verity.agent.llm import OpenAICompatModel, ScriptedModel, tool_call  # noqa: E402
from verity.agent.loop import cost_usd, run_assessment  # noqa: E402


def grade(case: dict, found: list[str]) -> dict:
    expected, optional, got = set(case["expected"]), set(case.get("optional", [])), set(found)
    hits = expected & got
    false_pos = sorted(got - expected - optional)
    recall = len(hits) / len(expected) if expected else 1.0
    return {"recall": round(recall, 3), "missed": sorted(expected - got), "false_positives": false_pos,
            "passed": recall == 1.0 and not false_pos}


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


def run_case(case_dir: Path, agent: str, model_name: str | None, max_steps: int, loop: str = "raw") -> dict:
    env = FixtureEnv.load(case_dir)
    try:
        if loop in LOOPS:
            import importlib
            module, fn = LOOPS[loop]
            r = getattr(importlib.import_module(module), fn)(env, model_name, trace_dir=ROOT.parent / "traces",
                                                              max_steps=max_steps)
        else:
            r = run_assessment(env, make_model(agent, model_name), trace_dir=ROOT.parent / "traces", max_steps=max_steps)
    except Exception as e:  # one broken case must not kill the whole run
        return {"id": env.case["id"], "error": f"{type(e).__name__}: {e}", "passed": False, "recall": 0.0,
                "missed": env.case["expected"], "false_positives": []}
    found = [f.weakness for f in r.findings]
    g = grade(env.case, found)
    if r.stop_reason != "finished":  # a run that crashed or stopped early checked nothing: never a pass
        g["passed"] = False
    return {"id": env.case["id"], "note": env.case.get("note", ""), "expected": env.case["expected"], "found": found,
            **g, "rejected": r.rejected, "steps": r.steps, "stop": r.stop_reason,
            "unknowns": len(r.unknowns), "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
            "latency_s": round(r.latency_ms / 1000, 1), "trace": str(r.trace_path)}


def main(argv=None) -> int:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["llm", "null", "script"], default="llm")
    ap.add_argument("--model", default=None)
    ap.add_argument("--cases", nargs="*", help="case ids (default: all)")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--max-steps", type=int, default=20)
    ap.add_argument("--loop", choices=["raw", *LOOPS], default="raw", help="hand-written loop (raw) or a framework build")
    args = ap.parse_args(argv)

    dirs = sorted(p for p in (ROOT / "cases").iterdir() if (p / "case.json").exists())
    if args.cases:
        dirs = [d for d in dirs if d.name in args.cases]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = list(pool.map(lambda d: run_case(d, args.agent, args.model, args.max_steps, args.loop), dirs))

    print(f"\n{'case':<9} {'pass':<5} {'recall':<7} {'missed':<34} {'false positives':<26} {'rej':<4} {'steps':<5} time")
    for r in rows:
        print(f"{r['id']:<9} {'PASS' if r['passed'] else 'FAIL':<5} {r['recall']:<7} {','.join(r['missed'])[:33]:<34} "
              f"{','.join(r['false_positives'])[:25]:<26} {r.get('rejected', '-')!s:<4} {r.get('steps', '-')!s:<5} "
              f"{r.get('latency_s', '-')}s" + (f"  ERROR {r['error'][:60]}" if "error" in r else ""))
    n = len(rows)
    passed = sum(r["passed"] for r in rows)
    summary = {
        "agent": args.agent, "loop": args.loop, "model": args.model, "cases": n, "passed": passed,
        "pass_rate": round(passed / n, 3) if n else 0,
        "mean_recall": round(sum(r["recall"] for r in rows) / n, 3) if n else 0,
        "false_positives": sum(len(r["false_positives"]) for r in rows),
        "rejected_findings": sum(r.get("rejected", 0) for r in rows),
        "prompt_tokens": sum(r.get("prompt_tokens", 0) for r in rows),
        "completion_tokens": sum(r.get("completion_tokens", 0) for r in rows),
        "mean_latency_s": round(sum(r.get("latency_s", 0) for r in rows) / n, 1) if n else 0,
    }
    cost = cost_usd(summary["prompt_tokens"], summary["completion_tokens"])  # None unless prices are set in .env
    summary["cost_usd_per_case"] = round(cost / n, 4) if cost is not None and n else None
    print(f"\nPassed {passed}/{n} · mean recall {summary['mean_recall']} · false positives {summary['false_positives']}"
          f" · rejected {summary['rejected_findings']} · tokens {summary['prompt_tokens']}+{summary['completion_tokens']}"
          f" · mean {summary['mean_latency_s']}s/case"
          + (f" · ${summary['cost_usd_per_case']}/case" if summary["cost_usd_per_case"] is not None else ""))
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    path = out / f"{stamp}-{args.agent}{'' if args.loop == 'raw' else '-' + args.loop}.json"
    path.write_text(json.dumps({"summary": summary, "cases": rows}, indent=2))
    print(f"Results: {path}")
    return 0 if passed == n else 1


if __name__ == "__main__":
    raise SystemExit(main())
