"""Run the golden set against the live agent and print a pass/fail table.

  uv run python evals/run_evals.py [--engine raw|fw|adk] [--model claude/haiku] [--only R01,A03] [--workers 2]
                                   [--split dev|heldout] [--repeat 3] [--smoke]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import ledger  # noqa: E402
from agent.cli import run  # noqa: E402
from agent.config import load_settings  # noqa: E402
from agent.prompts import ASK_SYSTEM, RECORD_SYSTEM, record_user  # noqa: E402
from agent.tools import Toolbox, always_yes  # noqa: E402
from agent.trace import Tracer  # noqa: E402
from evals.checks import check_ask, check_record, check_trajectory, failure_category, summarize  # noqa: E402


def _en(app: Path) -> dict:
    return json.loads((app / "lib/l10n/app_en.arb").read_text(encoding="utf-8"))


def _patch_log(path: Path, patch: dict) -> None:
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for d in lines:
        if d["id"] == patch["id"]:
            d.update(patch["set"])
    path.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in lines), encoding="utf-8")


def _steps(trace: Path) -> list[dict]:
    return [json.loads(line) for line in trace.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_case(case: dict, engine: str, model: str | None, run_no: int = 1) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp) / "app"
        shutil.copytree(ROOT / "demo_app/lib", app / "lib")
        shutil.copytree(ROOT / "demo_app/decisions", app / "decisions")
        if case.get("log_patch"):  # plant data in the log, e.g. an injected instruction the agent reads via a tool
            _patch_log(app / "decisions/decisions.jsonl", case["log_patch"])
        s = replace(load_settings(), app_dir=app, **({"model": model} if model else {}))
        tracer = Tracer(f"eval-{case['id']}")
        t0 = time.monotonic()
        stored: dict = {}  # what the LLM judge needs later (evals/judge.py results <file>)
        if case["mode"] == "record":
            notes = case.get("notes") or (ROOT / case["notes_file"]).read_text(encoding="utf-8")
            call_id = Path(case.get("notes_file", case["id"])).stem
            tb = Toolbox(s, notes_text=notes, call_id=call_id, call_date="2026-12-05", confirmer=always_yes,
                         applied_by="eval")
            before = _en(app)
            out = run(engine, RECORD_SYSTEM, record_user(notes, call_id), tb, tracer, s)
            new = [d for d in ledger.load(s.log_path) if d.id in tb.decisions_written]
            fails = check_record(case["expect"], new, before, _en(app))
            stored = {"notes": notes, "decisions": [asdict(d) for d in new]}
        else:
            out = run(engine, ASK_SYSTEM, case["question"], Toolbox(s, read_only=True), tracer, s)
            fails = check_ask(case["expect"], out)
            stored = {"question": case["question"]}
        if out.startswith(("ERROR", "STOPPED")):
            fails.insert(0, out[:200])
        outcome_pass = not fails
        steps = _steps(tracer.path)
        fails += check_trajectory(steps, case["mode"])
        summary = steps[-1]
        return {"id": case["id"], "run": run_no, "category": case.get("category", "uncategorised"),
                "split": case.get("split", "dev"), "source": case.get("source", ""),
                "pass": not fails, "outcome_pass": outcome_pass, "fails": fails, "seconds": round(time.monotonic() - t0, 1),
                "tokens": summary["prompt_tokens"] + summary["completion_tokens"],
                "cost_usd": summary.get("cost_usd", 0.0), "retries": summary.get("retries", 0),
                "model_calls": summary["model_calls"], "trace": summary["trace"], "output": out, **stored}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["raw", "fw", "adk"], default="fw")
    ap.add_argument("--model", default=None)
    ap.add_argument("--only", default=None, help="comma-separated case id prefixes")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--split", choices=["dev", "heldout"], default=None, help="only cases in this split")
    ap.add_argument("--smoke", action="store_true", help="one fast case per category (~1 min with 4 workers)")
    ap.add_argument("--repeat", type=int, default=1, help="run every case N times (flakiness)")
    a = ap.parse_args()
    cases = yaml.safe_load((ROOT / "evals/cases.yaml").read_text(encoding="utf-8"))
    if a.only:
        cases = [c for c in cases if any(c["id"].startswith(p) for p in a.only.split(","))]
    if a.smoke:
        cases = [c for c in cases if c.get("smoke")]
    if a.split:
        cases = [c for c in cases if c.get("split", "dev") == a.split]
    jobs = [(c, i + 1) for i in range(a.repeat) for c in cases]
    with ThreadPoolExecutor(a.workers) as ex:
        results = list(ex.map(lambda j: run_case(j[0], a.engine, a.model, j[1]), jobs))

    model = a.model or load_settings().model
    print(f"\nengine={a.engine} model={model}\n")
    for r in results:
        print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['id']:<40} {r['seconds']:>6}s {r['tokens']:>7} tok "
              f"${r['cost_usd']:.4f}" + (f"  (run {r['run']})" if a.repeat > 1 else ""))
        for f in r["fails"]:
            print(f"        - [{failure_category(f)}] {f}")
    n = sum(r["pass"] for r in results)
    secs = [r["seconds"] for r in results]
    toks = [r["tokens"] for r in results]
    cost = [r["cost_usd"] for r in results]
    print(f"\n{n}/{len(results)} passed  |  avg {sum(secs)/len(secs):.1f}s, avg {sum(toks)/len(toks):.0f} tokens, "
          f"avg ${sum(cost)/len(cost):.4f} per case (API-equivalent)")
    summ = summarize(results)
    o = summ["overall"]
    print(f"\npass rate:        {o['rate']:.1%} (95% CI {o['ci95'][0]:.0%}–{o['ci95'][1]:.0%})")
    print("by case category: " + ", ".join(f"{k} {p}/{t}" for k, (p, t) in summ["by_category"].items()))
    print("by split:         " + ", ".join(f"{k} {p}/{t}" for k, (p, t) in summ["by_split"].items()))
    print("failures:         " + (", ".join(f"{k} {n}" for k, n in summ["failures"].items()) or "none"))
    outcome = sum(r["outcome_pass"] for r in results)
    print(f"outcome-only:     {outcome}/{len(results)} (trajectory checks off)")
    if a.repeat > 1:
        flaky = [k for k, c in summ["cases"].items() if 0 < c["passed"] < c["runs"]]
        print(f"pass^{a.repeat}:          {summ['pass_all_runs'][0]}/{summ['pass_all_runs'][1]} cases passed every run;"
              f" flaky: {', '.join(flaky) or 'none'}")
    out = ROOT / "evals/results" / f"{datetime.now():%Y%m%d-%H%M%S}-{a.engine}-{model.replace('/', '_')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"engine": a.engine, "model": model, "passed": n, "total": len(results),
                               "avg_cost_usd": round(sum(cost) / len(cost), 6), "repeat": a.repeat,
                               "split": a.split or "all", "summary": summ,
                               "results": results}, indent=2, ensure_ascii=False))
    print(f"results: {out.relative_to(ROOT)}")
    return 0 if n == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
