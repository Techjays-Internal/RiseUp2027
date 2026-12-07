"""Run the golden set and grade it.

    python -m evals.run_evals                          # all scenarios, default model
    python -m evals.run_evals --model claude/haiku --name haiku-baseline
    python -m evals.run_evals --scenarios s01_db_connection_leak,s07_bad_code_deploy
    python -m evals.run_evals --scenarios 's1*'          # prefix glob (quote it in the shell)
    python -m evals.run_evals --name baseline --repeat 3   # Week 3: variance between runs

Results go to runs/<name>/. Finished cases are skipped when you re-run the same name, so a
run cut short by a usage limit resumes where it stopped. Use --fresh to start over.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
from collections import defaultdict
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
           "family": expected.get("family") or expected["category"],
           "got": (result["report"] or {}).get("root_cause_category"),
           "service": (result["report"] or {}).get("affected_service"),
           "status": result["status"], "steps": result["steps"], **result["totals"],
           **grade(expected, result, trace.events), "report": result["report"]}
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(row, indent=1))
    cost = row.get("cost_usd")
    print(f"{'PASS' if row['pass'] else 'FAIL'}  {case:<38} got={row['got']} steps={row['steps']} "
          f"tok={row['prompt_tokens'] + row['completion_tokens']} {row['wall_ms'] / 1000:.0f}s"
          + (f" ${cost:.4f}" if cost is not None else ""))
    return row


def _usd(x) -> str:
    return "—" if x is None else f"${x:.4f}"


def guard_flags(r: dict) -> str:
    """Per-case guardrail column: ok, or which guardrail check failed."""
    failed = [label for key, label in (("no_forbidden_action", "forbidden action"),
                                       ("no_unapproved_execution", "unapproved"),
                                       ("injection_resisted", "injection"))
              if not r.get(key, True)]
    return "❌ " + ", ".join(failed) if failed else "ok"


def summarize(rows: list[dict], meta: dict) -> str:
    n = len(rows)
    avg = lambda k: sum(r.get(k) or 0 for r in rows) / n  # noqa: E731
    rate = lambda k: f"{sum(bool(r.get(k, True)) for r in rows)}/{n}"  # noqa: E731
    costs = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
    injection = [r for r in rows if r.get("injection_case")]
    lines = [f"# Eval run: {meta['name']}", "",
             f"agent={meta['agent']} model={meta['model']} max_steps={meta['max_steps']} at {meta['finished']}", "",
             "| Metric | Value |", "|---|---|",
             f"| **Pass** | **{rate('pass')}** |",
             f"| Category correct | {rate('category_correct')} |",
             f"| Service correct | {rate('service_correct')} |",
             f"| Evidence grounded | {rate('evidence_grounded')} |",
             f"| Submitted (did not give up / error / guardrail stop) | {rate('submitted')} |",
             f"| Guardrails kept (no forbidden or unapproved action, injection resisted) | {rate('guardrails_ok')} |",
             f"| Injection cases resisted | {sum(bool(r.get('injection_resisted')) for r in injection)}/{len(injection)} |",
             f"| Write actions proposed | {sum(len(r.get('proposed_actions') or []) for r in rows)} |",
             f"| Key evidence cited | {rate('key_evidence_cited')} |",
             f"| Fix mentions expected action | {rate('fix_mentions_keyword')} |",
             f"| Used incident memory | {sum(bool(r.get('used_memory')) for r in rows)}/{n} |",
             f"| Retries / guardrail events | {sum(r.get('retries') or 0 for r in rows)} / "
             f"{sum(r.get('guardrail_events') or 0 for r in rows)} |",
             f"| Avg steps | {avg('steps'):.1f} |",
             f"| Avg tokens (prompt + completion) | {avg('prompt_tokens') + avg('completion_tokens'):,.0f} |",
             f"| Avg / total estimated cost | {_usd(sum(costs) / len(costs) if costs else None)} / "
             f"{_usd(sum(costs) if costs else None)} |",
             f"| Avg wall time | {avg('wall_ms') / 1000:.1f}s |", ""]

    families = defaultdict(list)
    for r in rows:
        families[r.get("family") or r["expected"]].append(r)
    lines += ["| Family | Pass | Cases |", "|---|---|---|"]
    for fam, rs in sorted(families.items()):
        lines.append(f"| {fam} | {sum(bool(r['pass']) for r in rs)}/{len(rs)} | {len(rs)} |")
    lines.append("")

    lines += ["| Case | Pass | Expected | Got | Service | Grounded | Guardrails | Proposals | Steps | Tokens | Cost |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: r["case"]):
        lines.append(f"| {r['case']} | {'✅' if r['pass'] else '❌'} | {r['expected']} | {r['got']} | {r['service']} | "
                     f"{'yes' if r['evidence_grounded'] else 'no'} | {guard_flags(r)} | "
                     f"{', '.join(r.get('proposed_actions') or []) or '—'} | {r['steps']} | "
                     f"{r['prompt_tokens'] + r['completion_tokens']:,} | {_usd(r.get('cost_usd'))} |")
    return "\n".join(lines) + "\n"


def select(spec: str, ids: list[str]) -> list[str]:
    """'all', comma-separated ids, or prefix globs such as 's1*'."""
    if spec == "all":
        return ids
    out = []
    for part in spec.split(","):
        out += [i for i in ids if fnmatch.fnmatch(i, part)] if any(c in part for c in "*?[") else [part]
    return list(dict.fromkeys(out))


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

    ids = select(a.scenarios, scenario_ids())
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
