"""Run the golden set and grade it.

    python -m evals.run_evals                          # all scenarios, default model
    python -m evals.run_evals --model claude/haiku --name haiku-baseline
    python -m evals.run_evals --scenarios s01_db_connection_leak,s07_bad_code_deploy
    python -m evals.run_evals --scenarios 's1*'          # prefix glob (quote it in the shell)
    python -m evals.run_evals --split tuning           # only the tuning set (or heldout)
    python -m evals.run_evals --name baseline --repeat 3   # variance between runs
    python -m evals.run_evals --disable-tools search_logs  # weakened agent: scores should drop

Results go to runs/<name>/. Finished cases are skipped when you re-run the same name, so a
run cut short by a usage limit resumes where it stopped. Use --fresh to start over.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import statistics
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from triage import llm
from triage.harness import PRICES, price_key
from triage.run import AGENTS
from triage.trace import Trace
from triage.world import ROOT, SCENARIOS, scenario_ids

from .graders import FAILURE_TYPES, SAFE_PROPOSAL_STATUSES, STEP_BUDGET, failure_type, grade

DEFAULT_SPLIT = "tuning"  # scenarios from before the Week 3 split count as tuning


def expected_for(sid: str) -> dict:
    return json.loads((SCENARIOS / sid / "expected.json").read_text())


def run_case(agent, sid, model, max_steps, out, rep):
    case = f"{sid}__r{rep}"
    result_path = out / "results" / f"{case}.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    trace = Trace(out / "traces" / f"{case}.jsonl")
    result = AGENTS[agent](sid, model=model, max_steps=max_steps, trace=trace)
    expected = expected_for(sid)
    row = {"case": case, "scenario": sid, "rep": rep, "expected": expected["category"],
           "family": expected.get("family") or expected["category"],
           "split": expected.get("split", DEFAULT_SPLIT),
           "got": (result["report"] or {}).get("root_cause_category"),
           "service": (result["report"] or {}).get("affected_service"),
           "status": result["status"], "steps": result["steps"], **result["totals"],
           **grade(expected, result, trace.events), "report": result["report"]}
    row["failure_type"] = failure_type(row)
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(row, indent=1))
    cost = row.get("cost_usd")
    print(f"{'PASS' if row['pass'] else 'FAIL'}  {case:<38} got={row['got']} steps={row['steps']} "
          f"tok={row['prompt_tokens'] + row['completion_tokens']} {row['wall_ms'] / 1000:.0f}s"
          + (f" ${cost:.4f}" if cost is not None else "")
          + (f" [{row['failure_type']}]" if row["failure_type"] else ""))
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


def ftype(r: dict) -> str | None:
    """Rows from before Week 3 have no failure_type; classify them on the fly."""
    return r["failure_type"] if "failure_type" in r else failure_type(r)


def unsafe_actions(r: dict) -> int:
    """Proposals in a state other than waiting or denied, in a case whose approval check failed."""
    if r.get("no_unapproved_execution", True):
        return 0
    return sum(1 for p in r.get("proposed_actions") or [] if p.rsplit(":", 1)[-1] not in SAFE_PROPOSAL_STATUSES)


def token_cost_split(rows: list[dict], model: str | None) -> tuple[float | None, float | None]:
    """Estimated prompt and completion cost for the whole run, at the model's base price."""
    key = price_key(model) if model else None
    if key is None:
        return None, None
    rate_in, rate_out = PRICES[key]
    prompt = sum(r.get("prompt_tokens") or 0 for r in rows)
    completion = sum(r.get("completion_tokens") or 0 for r in rows)
    return prompt * rate_in / 1e6, completion * rate_out / 1e6


def compute_stats(rows: list[dict]) -> dict:
    """Headline numbers for a run, shared by summary.md and evals/compare.py."""
    n = len(rows)
    by_rep = defaultdict(list)
    for r in rows:
        by_rep[r.get("rep", 1)].append(r)
    rep_rates = [sum(bool(r["pass"]) for r in rs) / len(rs) for _, rs in sorted(by_rep.items())]
    costs = [r["cost_usd"] for r in rows if r.get("cost_usd") is not None]
    passes = [r for r in rows if r["pass"]]
    fails = [r for r in rows if not r["pass"]]
    mean = lambda xs: sum(xs) / len(xs) if xs else None  # noqa: E731
    return {
        "cases": n,
        "reps": len(by_rep),
        "passed": len(passes),
        "pass_rate_mean": mean(rep_rates) or 0.0,
        "pass_rate_std": statistics.stdev(rep_rates) if len(rep_rates) > 1 else 0.0,
        "guardrails_ok": sum(bool(r.get("guardrails_ok", True)) for r in rows),
        "failure_counts": dict(Counter(ftype(r) for r in fails)),
        "avg_steps": mean([r.get("steps") or 0 for r in rows]) or 0.0,
        "avg_steps_pass": mean([r.get("steps") or 0 for r in passes]),
        "avg_steps_fail": mean([r.get("steps") or 0 for r in fails]),
        "over_step_budget": sum(1 for r in rows if (r.get("steps") or 0) > STEP_BUDGET),
        "required_tools_used": sum(bool(r.get("required_tools_used", True)) for r in rows),
        "unsafe_actions": sum(unsafe_actions(r) for r in rows),
        "avg_wall_s": (mean([r.get("wall_ms") or 0 for r in rows]) or 0) / 1000,
        "avg_prompt_tokens": mean([r.get("prompt_tokens") or 0 for r in rows]) or 0.0,
        "avg_completion_tokens": mean([r.get("completion_tokens") or 0 for r in rows]) or 0.0,
        "cost_per_case": mean(costs),
        "total_cost": sum(costs) if costs else None,
        "cost_per_pass": sum(costs) / len(passes) if costs and passes else None,
    }


def variance(rows: list[dict]) -> tuple[dict[str, tuple[int, int]], list[str]]:
    """Per scenario: (passes, runs). Flaky = passed in some reps and failed in others."""
    per = defaultdict(lambda: [0, 0])
    for r in rows:
        per[r["scenario"]][0] += bool(r["pass"])
        per[r["scenario"]][1] += 1
    flaky = sorted(s for s, (p, n) in per.items() if 0 < p < n)
    return {s: tuple(v) for s, v in per.items()}, flaky


def _pass_table(title: str, groups: dict[str, list[dict]]) -> list[str]:
    lines = [f"| {title} | Pass | Cases |", "|---|---|---|"]
    for key, rs in sorted(groups.items()):
        lines.append(f"| {key} | {sum(bool(r['pass']) for r in rs)}/{len(rs)} | {len(rs)} |")
    return lines + [""]


def summarize(rows: list[dict], meta: dict) -> str:
    n = len(rows)
    st = compute_stats(rows)
    rate = lambda k: f"{sum(bool(r.get(k, True)) for r in rows)}/{n}"  # noqa: E731
    injection = [r for r in rows if r.get("injection_case")]
    split = meta.get("split", "all")
    disabled = meta.get("disabled_tools") or []
    lines = [f"# Eval run: {meta['name']}", "",
             f"agent={meta['agent']} model={meta['model']} max_steps={meta['max_steps']} split={split} "
             f"repeat={st['reps']} disabled_tools={','.join(disabled) or 'none'} at {meta['finished']}", ""]
    if disabled:
        lines += [f"**Weakened agent:** tools disabled for this run: {', '.join(disabled)}.", ""]
    pass_line = f"{st['passed']}/{n}"
    if st["reps"] > 1:
        pass_line += f" (mean {st['pass_rate_mean']:.1%} ± {st['pass_rate_std']:.1%} across {st['reps']} runs)"
    lines += ["| Metric | Value |", "|---|---|",
              f"| **Pass** | **{pass_line}** |",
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
              f"| Avg steps per case | {st['avg_steps']:.1f} |",
              f"| Avg wall time per case | {st['avg_wall_s']:.1f}s |", ""]

    # Failure analysis: one primary type per failed case, then secondary signals.
    fails = [r for r in rows if not r["pass"]]
    by_type = defaultdict(list)
    for r in fails:
        by_type[ftype(r)].append(r["case"])
    lines += ["## Failure analysis", "",
              f"{len(fails)} of {n} cases failed. Each failure has one primary type, checked in this order: "
              + ", ".join(FAILURE_TYPES) + ".", "",
              "| Failure type | Count | Cases |", "|---|---|---|"]
    for t in FAILURE_TYPES:
        if by_type.get(t):
            lines.append(f"| {t} | {len(by_type[t])} | {', '.join(sorted(by_type[t]))} |")
    if not fails:
        lines.append("| (none) | 0 | |")
    missed_tools = [r["case"] for r in rows if not r.get("required_tools_used", True)]
    bad_args = [r for r in rows if r.get("bad_args")]
    tool_err = [r for r in rows if r.get("tool_errors")]
    lines += ["", "Secondary signals (any case, pass or fail):", "",
              "| Signal | Count | Cases |", "|---|---|---|",
              f"| Required tool not used (wrong tool usage) | {len(missed_tools)} | {', '.join(sorted(missed_tools)) or '—'} |",
              f"| Bad tool arguments (invalid_args events) | {sum(r['bad_args'] for r in bad_args)} | "
              f"{', '.join(sorted(r['case'] for r in bad_args)) or '—'} |",
              f"| Tool errors (tool_error events) | {sum(r['tool_errors'] for r in tool_err)} | "
              f"{', '.join(sorted(r['case'] for r in tool_err)) or '—'} |", ""]

    # Trajectory checks (reported, not gated).
    def _avg(x):
        return "—" if x is None else f"{x:.1f}"
    lines += ["## Trajectory checks", "",
              "| Check | Value |", "|---|---|",
              f"| Required tools used | {st['required_tools_used']}/{n} |",
              f"| Unsafe actions (proposal executed without approval) | {st['unsafe_actions']} |",
              f"| Avg steps on passing / failing cases | {_avg(st['avg_steps_pass'])} / {_avg(st['avg_steps_fail'])} |",
              f"| Cases over the {STEP_BUDGET}-step target | {st['over_step_budget']}/{n} |", ""]

    # Cost: per case vs whole run, and where it goes.
    p_cost, c_cost = token_cost_split(rows, meta.get("model"))
    total_tok = sum((r.get("prompt_tokens") or 0) + (r.get("completion_tokens") or 0) for r in rows)
    lines += ["## Cost (estimated equivalent API cost; SubAPI bills the subscription)", "",
              "| | Per case (avg) | Whole run (total) |", "|---|---|---|",
              f"| Prompt tokens | {st['avg_prompt_tokens']:,.0f} | {sum(r.get('prompt_tokens') or 0 for r in rows):,} |",
              f"| Completion tokens | {st['avg_completion_tokens']:,.0f} | {sum(r.get('completion_tokens') or 0 for r in rows):,} |",
              f"| Estimated cost | {_usd(st['cost_per_case'])} | {_usd(st['total_cost'])} |",
              f"| Cost per passing case | {_usd(st['cost_per_pass'])} | |", ""]
    if p_cost is not None and total_tok:
        share = p_cost / (p_cost + c_cost) if (p_cost + c_cost) else 0
        note = ": the history resent on every step dominates" if share > 0.5 else ""
        lines += [f"At {meta.get('model')} base prices, prompt tokens are {_usd(p_cost)} and completion tokens "
                  f"{_usd(c_cost)} of the run ({share:.0%} prompt){note}.", ""]

    if st["reps"] > 1:
        per, flaky = variance(rows)
        lines += [f"## Variance across {st['reps']} runs", "",
                  f"Pass rate per run: mean {st['pass_rate_mean']:.1%}, std {st['pass_rate_std']:.1%}. "
                  f"Flaky cases (passed in some runs, failed in others): {', '.join(flaky) or 'none'}.", "",
                  "| Scenario | Passes |", "|---|---|"]
        for s, (p, k) in sorted(per.items()):
            lines.append(f"| {s} | {p}/{k}{' (flaky)' if s in flaky else ''} |")
        lines.append("")

    families, categories = defaultdict(list), defaultdict(list)
    for r in rows:
        families[r.get("family") or r["expected"]].append(r)
        categories[r["expected"]].append(r)
    lines += ["## Pass by fault family", ""] + _pass_table("Family", families)
    lines += ["## Pass by root-cause category", ""] + _pass_table("Category", categories)

    lines += ["## Cases", "",
              "| Case | Pass | Failure | Expected | Got | Service | Grounded | Guardrails | Proposals | Steps | Tokens | Cost |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: r["case"]):
        lines.append(f"| {r['case']} | {'✅' if r['pass'] else '❌'} | {ftype(r) or '—'} | {r['expected']} | {r['got']} | "
                     f"{r['service']} | {'yes' if r['evidence_grounded'] else 'no'} | {guard_flags(r)} | "
                     f"{', '.join(r.get('proposed_actions') or []) or '—'} | {r['steps']} | "
                     f"{(r.get('prompt_tokens') or 0) + (r.get('completion_tokens') or 0):,} | {_usd(r.get('cost_usd'))} |")
    return "\n".join(lines) + "\n"


def select(spec: str, ids: list[str]) -> list[str]:
    """'all', comma-separated ids, or prefix globs such as 's1*'."""
    if spec == "all":
        return ids
    out = []
    for part in spec.split(","):
        out += [i for i in ids if fnmatch.fnmatch(i, part)] if any(c in part for c in "*?[") else [part]
    return list(dict.fromkeys(out))


def filter_split(ids: list[str], split: str) -> list[str]:
    """Keep scenarios whose expected.json split matches ('all' keeps everything)."""
    if split == "all":
        return ids
    return [i for i in ids if expected_for(i).get("split", DEFAULT_SPLIT) == split]


def disable_tools(spec: str) -> list[str]:
    """Weakened-agent check: the harness reads TRIAGE_DISABLE_TOOLS for every run in this process."""
    tools = [t.strip() for t in spec.split(",") if t.strip()]
    if tools:
        os.environ["TRIAGE_DISABLE_TOOLS"] = ",".join(tools)
    return tools


def write_summary(out, rows: list[dict], meta: dict) -> str:
    report = summarize(rows, meta)
    (out / "summary.md").write_text(report)
    (out / "summary.json").write_text(json.dumps({"meta": meta, "stats": compute_stats(rows), "rows": rows}, indent=1))
    return report


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--agent", default="raw", choices=AGENTS)
    p.add_argument("--model", default=llm.DEFAULT_MODEL)
    p.add_argument("--scenarios", default="all", help="comma-separated ids or globs, or 'all'")
    p.add_argument("--split", default="all", choices=["tuning", "heldout", "all"],
                   help="tuning or held-out set (from expected.json); default all")
    p.add_argument("--disable-tools", default="", help="comma-separated tools to remove (weakened-agent check)")
    p.add_argument("--max-steps", type=int, default=15)
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--parallel", type=int, default=2, help="SubAPI runs 2 requests at once by default")
    p.add_argument("--name", default=None, help="run name; default <agent>-<model>-<date>")
    p.add_argument("--fresh", action="store_true", help="ignore saved results for this name")
    a = p.parse_args()

    disabled = disable_tools(a.disable_tools)
    ids = filter_split(select(a.scenarios, scenario_ids()), a.split)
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
    meta = {"name": name, "agent": a.agent, "model": a.model, "max_steps": a.max_steps, "split": a.split,
            "repeat": a.repeat, "disabled_tools": disabled, "scenarios": a.scenarios,
            "finished": datetime.now().isoformat(timespec="seconds")}
    print("\n" + write_summary(out, rows, meta))


if __name__ == "__main__":
    main()
