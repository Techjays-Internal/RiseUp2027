"""Run the golden set: python -m evals.run_evals [--model M | --model fake] [--cases 03,07] [--split dev]"""
from __future__ import annotations

import argparse
import json
import pathlib
from datetime import datetime, timezone

from dotenv import load_dotenv

from agent.actions import PendingActions
from agent.engine import investigate
from agent.policy import Policy
from agent.loop import MAX_STEPS
from agent.schemas import Period
from agent.store import LogStore, parse_time
from agent.trace import Trace
from evals.fake_model import ScriptedModel, pai_function_model
from evals.graders.code import grade
from evals.scorecard import render as render_scorecard
from evals.scorecard import scorecard
from evals.tagging import by_category, load_events, summarise, tag_failures

ROOT = pathlib.Path(__file__).resolve().parents[1]
CASES = ROOT / "evals" / "cases"
RESULTS = ROOT / "evals" / "results"


HELDOUT_LOCK = "heldout.lock.json"


def heldout_lock_problem(split: str, model: str, force: bool, results_dir: pathlib.Path) -> str | None:
    """None if the run may go ahead, else why not. The held-out split is run once per real model: tuning on it
    would make its score meaningless. The scripted model (a plumbing check) is never locked."""
    if split != "heldout" or model == "fake" or force:
        return None
    lock = results_dir / HELDOUT_LOCK
    if not lock.exists():
        return None
    try:
        n = len(json.loads(lock.read_text()).get("runs", []))
    except (OSError, ValueError, AttributeError):
        return f"{lock.name} is unreadable; refusing to run the held-out split. Inspect it, or pass --force."
    return f"the held-out split was already run against a real model ({n} time(s), see {lock.name}). Pass --force to run it again; the rerun is recorded."


def write_heldout_lock(engine: str, model: str, cases: int, results_dir: pathlib.Path, forced: bool = False) -> None:
    lock = results_dir / HELDOUT_LOCK
    try:
        runs = json.loads(lock.read_text()).get("runs", []) if lock.exists() else []
    except (OSError, ValueError, AttributeError):
        runs = []
        try:
            lock.rename(lock.with_name(lock.name + ".corrupt"))   # keep the history that cannot be read; do not erase it
        except OSError:
            pass
    runs.append({"at": datetime.now(timezone.utc).isoformat(), "engine": engine, "model": model, "cases": cases, "forced": forced})
    results_dir.mkdir(exist_ok=True)
    lock.write_text(json.dumps({"runs": runs}, indent=2))


def run_case(case_dir: pathlib.Path, model: str, max_steps: int, engine: str, max_cost: float | None = None) -> dict:
    key = json.loads((case_dir / "answer.json").read_text())
    store = LogStore.from_parquet(case_dir / "window.parquet")
    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    complete = ScriptedModel() if (model == "fake" and engine == "raw") else None
    model_obj = pai_function_model() if (model == "fake" and engine == "pydantic_ai") else model
    trace = Trace(run_id=f"{case_dir.name}-{datetime.now(timezone.utc):%H%M%S}")
    try:
        report, run, trace = investigate(period, store, model=model_obj, trace=trace, max_steps=max_steps,
                                         engine=engine, complete=complete, max_cost=max_cost,
                                         policy=Policy(key.get("policy", {}).get("allowlist", [])),
                                         actions=PendingActions(None, mode="auto_deny"))   # evals record actions and deny them all
    except Exception as e:  # a crash is a failed case, not a failed run
        return {"case": case_dir.name, "passed": False, "failed": ["crash"], "tags": ["gave_up_early"],
                "error": f"{type(e).__name__}: {e}"[:300]}
    g = grade(key, report.model_dump(mode="json"), store)
    if run.report is None:  # the engine filled in an "unclear" stand-in; that must never count as a pass
        g = {**g, "passed": False, "failed": [*g["failed"], "no_report"]}
    res = {"case": case_dir.name, **g, "stop_reason": run.stop_reason, "incomplete": report.incomplete}
    res["tags"] = tag_failures({**res, "verdict": report.verdict.value}, key, load_events(trace.path))
    return {**res, "steps": run.steps,
            "tokens": run.input_tokens + run.output_tokens,
            "verdict": report.verdict.value, "summary": report.summary[:400],
            "campaigns": [{"ips": c.source_ips, "technique": c.technique, "n": c.request_count} for c in report.campaigns],
            "actions": [f"{a.type.value} {a.target}" for a in report.recommended_actions],
            "rejected_actions": [f"{x.action.type.value} {x.action.target}: {x.reason}" for x in report.rejected_actions], "cost_usd": run.cost_usd,
            "latency_s": round(run.latency_ms / 1000, 1), "trace": str(trace.path.relative_to(ROOT)),
            "report": report.model_dump(mode="json")}      # the full report, for the report-quality judge


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help="LiteLLM model string, or 'fake' for the scripted policy")
    ap.add_argument("--split", default="dev")
    ap.add_argument("--cases", help="comma-separated id prefixes, e.g. 03,07")
    ap.add_argument("--max-steps", type=int, default=MAX_STEPS)
    ap.add_argument("--engine", default="pydantic_ai", choices=["pydantic_ai", "raw"])
    ap.add_argument("--disable-tools", default="", help="comma-separated tool names to remove (weakened-agent check)")
    ap.add_argument("--force", action="store_true", help="run the held-out split again (recorded in the lock file)")
    a = ap.parse_args()

    import os
    if a.disable_tools:
        os.environ["SHERLOG_DISABLE_TOOLS"] = a.disable_tools
    model = a.model or os.environ.get("SHERLOG_MODEL", "anthropic/claude-haiku-5-5")
    problem = heldout_lock_problem(a.split, model, a.force, RESULTS)
    if problem:
        print(f"refused: {problem}")
        return 2
    want = a.cases.split(",") if a.cases else None
    dirs = sorted(p for p in (CASES / a.split).iterdir() if p.is_dir() and (not want or p.name.split("_")[0] in want))
    results = []
    if a.split == "heldout" and model != "fake" and dirs:   # before any case runs, so an interrupted run still uses up the one run
        write_heldout_lock(a.engine, model, len(dirs), RESULTS, forced=a.force)
    print(f"model={model} engine={a.engine} split={a.split} cases={len(dirs)}" + (f" DISABLED={a.disable_tools}" if a.disable_tools else "") + "\n")
    for d in dirs:
        r = run_case(d, model, a.max_steps, a.engine)
        results.append(r)
        extra = f"  steps={r.get('steps')} tokens={r.get('tokens')} cost={r.get('cost_usd')}" if "steps" in r else f"  {r.get('error')}"
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['case']:24s}{'' if r['passed'] else ' failed=' + ','.join(r['failed'])}{extra}")
    n_pass = sum(r["passed"] for r in results)
    print(f"\n{n_pass}/{len(results)} passed")
    tags = summarise(results)
    if tags:
        print("failure tags: " + "; ".join(f"{t} x{len(c)} ({', '.join(c)})" for t, c in sorted(tags.items())))
    else:
        print("failure tags: none")
    sc = scorecard(results)
    print("\n" + render_scorecard(sc))
    cats = by_category(results)
    print("\npass rate by category:")
    for name, c in sorted(cats.items()):
        print(f"  {name:28s} {c['passed']}/{c['total']}" + (f"   failed: {', '.join(c['cases'])}" if c["cases"] else ""))
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{a.engine}-{model.replace('/', '_')}.json"
    out.write_text(json.dumps({"model": model, "engine": a.engine, "split": a.split, "disabled_tools": a.disable_tools, "max_steps": a.max_steps, "passed": n_pass, "total": len(results),
                               "tags": tags, "categories": cats, "scorecard": sc, "results": results}, indent=2, default=str))
    print(f"results: {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0 if n_pass == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
