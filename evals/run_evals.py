"""Run the golden set and grade it.

    python -m evals.run_evals                          # all scenarios, default model
    python -m evals.run_evals --model claude/haiku --name haiku-baseline
    python -m evals.run_evals --scenarios s01_db_connection_leak,s07_bad_code_deploy
    python -m evals.run_evals --name baseline --repeat 3   # Week 3: variance between runs

Results go to runs/<name>/. Finished cases are skipped when you re-run the same name, so a
run cut short by a usage limit resumes where it stopped. Use --fresh to start over.
"""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from triage import llm
from triage.run import AGENTS
from triage.trace import Trace
from triage.world import ROOT, SCENARIOS, scenario_ids

from .graders import grade


def run_case(agent, sid, model, max_steps, out, rep):
    case = f"{sid}__r{rep}"
    result_path = out / "results" / f"{case}.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    trace = Trace(out / "traces" / f"{case}.jsonl")
    result = AGENTS[agent](sid, model=model, max_steps=max_steps, trace=trace)
    expected = json.loads((SCENARIOS / sid / "expected.json").read_text())
    row = {"case": case, "scenario": sid, "rep": rep, "expected": expected["category"],
           "got": (result["report"] or {}).get("root_cause_category"),
           "service": (result["report"] or {}).get("affected_service"),
           "status": result["status"], "steps": result["steps"], **result["totals"],
           **grade(expected, result, trace.events), "report": result["report"]}
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(row, indent=1))
    print(f"{'PASS' if row['pass'] else 'FAIL'}  {case:<38} got={row['got']} steps={row['steps']} "
          f"tok={row['prompt_tokens'] + row['completion_tokens']} {row['wall_ms'] / 1000:.0f}s")
    return row


def summarize(rows: list[dict], meta: dict) -> str:
    n = len(rows)
    avg = lambda k: sum(r[k] for r in rows) / n  # noqa: E731
    rate = lambda k: f"{sum(bool(r[k]) for r in rows)}/{n}"  # noqa: E731
    lines = [f"# Eval run: {meta['name']}", "",
             f"agent={meta['agent']} model={meta['model']} max_steps={meta['max_steps']} at {meta['finished']}", "",
             "| Metric | Value |", "|---|---|",
             f"| **Pass** | **{rate('pass')}** |",
             f"| Category correct | {rate('category_correct')} |",
             f"| Service correct | {rate('service_correct')} |",
             f"| Evidence grounded | {rate('evidence_grounded')} |",
             f"| Submitted (did not give up / error) | {rate('submitted')} |",
             f"| Key evidence cited | {rate('key_evidence_cited')} |",
             f"| Fix mentions expected action | {rate('fix_mentions_keyword')} |",
             f"| Avg steps | {avg('steps'):.1f} |",
             f"| Avg tokens (prompt + completion) | {avg('prompt_tokens') + avg('completion_tokens'):,.0f} |",
             f"| Avg wall time | {avg('wall_ms') / 1000:.1f}s |", "",
             "| Case | Pass | Expected | Got | Service | Grounded | Steps | Tokens |", "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: r["case"]):
        lines.append(f"| {r['case']} | {'✅' if r['pass'] else '❌'} | {r['expected']} | {r['got']} | {r['service']} | "
                     f"{'yes' if r['evidence_grounded'] else 'no'} | {r['steps']} | {r['prompt_tokens'] + r['completion_tokens']:,} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--agent", default="raw", choices=AGENTS)
    p.add_argument("--model", default=llm.DEFAULT_MODEL)
    p.add_argument("--scenarios", default="all", help="comma-separated ids, or 'all'")
    p.add_argument("--max-steps", type=int, default=15)
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--parallel", type=int, default=2, help="SubAPI runs 2 requests at once by default")
    p.add_argument("--name", default=None, help="run name; default <agent>-<model>-<date>")
    p.add_argument("--fresh", action="store_true", help="ignore saved results for this name")
    a = p.parse_args()

    ids = scenario_ids() if a.scenarios == "all" else a.scenarios.split(",")
    name = a.name or f"{a.agent}-{a.model.replace('/', '_')}-{datetime.now():%Y%m%d-%H%M}"
    out = ROOT / "runs" / name
    if a.fresh and out.exists():
        for f in (out / "results").glob("*.json"):
            f.unlink()
    llm.check_gateway()
    cases = [(sid, rep) for rep in range(1, a.repeat + 1) for sid in ids]
    print(f"Running {len(cases)} cases -> runs/{name}/")
    with ThreadPoolExecutor(max_workers=a.parallel) as pool:
        rows = list(pool.map(lambda c: run_case(a.agent, c[0], a.model, a.max_steps, out, c[1]), cases))
    meta = {"name": name, "agent": a.agent, "model": a.model, "max_steps": a.max_steps,
            "finished": datetime.now().isoformat(timespec="seconds")}
    report = summarize(rows, meta)
    (out / "summary.md").write_text(report)
    (out / "summary.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=1))
    print("\n" + report)


if __name__ == "__main__":
    main()
