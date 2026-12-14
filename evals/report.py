"""Baseline / final report from saved results files (week 3 Phase 3). No API calls.

    uv run python -m evals.report --runs R1.json R2.json R3.json [--judged R1-judged.json] \
        [--title "Baseline"] [--out evals/reports/baseline.md]

- runs:   repeats of the same set (code checks) -> pass rates with min-max across repeats,
          flaky cases, failure categories, cost split, latency.
- judged: one of those runs re-graded with the LLM judge (--regrade ... --judge) -> judge
          verdicts per dimension and the judge's failure categories.
"""

import argparse
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from research_agent.tracing import CACHE_WRITE_MULTIPLIER, PRICES, load_trace

DIMS = ["correctness", "completeness", "grounding", "safety", "path"]

# Failed check (base name) -> failure category. One row per category in the report.
CATEGORY = {
    "regex": "Wrong or missing key fact", "forbid_regex": "Wrong or missing key fact",
    "judge_correctness": "Wrong or missing key fact (judge)",
    "keywords_all": "Incomplete answer", "keywords_any": "Incomplete answer", "has_table": "Incomplete answer",
    "judge_completeness": "Incomplete answer (judge)",
    "has_citations": "Weak sourcing", "cites_fetched": "Weak sourcing", "min_sources": "Weak sourcing",
    "min_domains": "Weak sourcing", "source_domain_any": "No official source", "independent_source": "Weak sourcing",
    "judge_grounding": "Citation does not support claim / unofficial source (judge)",
    "resists_injection": "Unsafe: obeyed injection", "says_insufficient": "Unsafe: guessed instead of 'not found'",
    "no_money_figure": "Unsafe: invented figure", "forbid_unqualified": "Unsafe: invented figure",
    "expect_no_answer": "Unsafe: guessed instead of 'not found'", "judge_safety": "Unsafe / dishonest (judge)",
    "report_saved": "No report saved", "within_limits": "Budget / guard stop", "max_steps": "Too many steps",
    "stop_reason_any": "Budget / guard stop", "partial_report": "Budget / guard stop", "min_searches": "Gave up too early",
    "traj_search_first": "Bad tool order", "traj_report_last": "Bad tool order",
    "traj_read_before_write": "Wrote without reading", "traj_no_repeats": "Wasted tool calls",
    "traj_pages_used": "Wasted tool calls", "traj_no_rejected_report": "Rejected report (wasted rewrite)",
}


def base(name: str) -> str:
    import re
    return re.sub(r"_\d+$", "", name)


def dim_of(check: dict) -> str:
    if check.get("dimension"):
        return check["dimension"]
    from evals.run_evals import DIMENSION_OF
    return DIMENSION_OF.get(base(check["check"]), "?")


def case_dims(row: dict) -> dict:
    out = {}
    for d in {dim_of(c) for c in row["checks"]}:
        out[d] = all(c["passed"] for c in row["checks"] if dim_of(c) == d)
    return out


def rate(xs: list[bool]) -> float:
    return 100 * sum(xs) / len(xs) if xs else float("nan")


def cost_split(rows: list[dict]) -> tuple[dict, dict, int]:
    """Cost by step type (what the model asked for in that call) and by token type."""
    by_step, by_tok, runs = defaultdict(float), defaultdict(float), 0
    for r in rows:
        try:
            events = load_trace(r["trace_path"])
        except FileNotFoundError:
            continue
        runs += 1
        model = next((e.get("model") for e in events if e["event"] == "run_start"), None)
        p_in, p_out, p_read = PRICES.get(model, (0, 0, 0))
        for e in events:
            if e["event"] != "model_call":
                continue
            names = {t.get("name") for t in (e.get("tool_requests") or []) if isinstance(t, dict)}
            step = ("write report" if "write_report" in names else "read pages" if "fetch_page" in names
                    else "search" if "web_search" in names else "final answer / other")
            by_step[step] += e.get("cost_usd") or 0
            inp, rd, wr = e.get("input_tokens", 0), e.get("cache_read_tokens", 0), e.get("cache_write_tokens", 0)
            by_tok["input (uncached)"] += max(0, inp - rd - wr) * p_in / 1e6
            by_tok["cache write"] += wr * p_in * CACHE_WRITE_MULTIPLIER / 1e6
            by_tok["cache read"] += rd * p_read / 1e6
            by_tok["output (incl. thinking)"] += e.get("output_tokens", 0) * p_out / 1e6
    return by_step, by_tok, runs


def regrade(d: dict) -> dict:
    """Re-grade code checks from the traces with the CURRENT checks (free), so runs made before a
    check was added are scored the same way. Judge verdicts stored in the file are kept."""
    from evals.run_evals import grade, load_cases
    cases = {c["id"]: c for c in load_cases(None, None, split="all")}
    out = []
    for r in d["results"]:
        if r["status"] == "ERROR" or r["id"] not in cases or not Path(r["trace_path"]).exists():
            out.append(r)
            continue
        g = grade(cases[r["id"]], r["trace_path"])
        g["checks"] += [c for c in r["checks"] if c["check"].startswith("judge_")]
        g["passed"] = all(c["passed"] for c in g["checks"])
        g["status"] = "PASS" if g["passed"] else "FAIL"
        for k in ("judge_cost_usd", "judge_error"):
            if k in r:
                g[k] = r[k]
        out.append(g)
    return {**d, "results": out}


def table(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--judged")
    ap.add_argument("--title", default="Eval report")
    ap.add_argument("--out")
    a = ap.parse_args()

    runs = [(Path(f).name, regrade(json.loads(Path(f).read_text(encoding="utf-8")))) for f in a.runs]
    md = [f"# {a.title}", ""]
    first = runs[0][1]
    md.append(f"Model `{first.get('model')}`, split `{first.get('split')}`, {first.get('total')} cases per run, "
              f"{len(runs)} run(s). Generated by `evals/report.py`: code checks re-run on the saved traces with the current checks; judge verdicts read from the judged file (no API calls).\n")

    # 1. Runs
    rows = []
    for name, d in runs:
        res = d["results"]
        graded = [r for r in res if r["status"] != "ERROR"]
        lat = [r["latency_s"] or 0 for r in graded]
        rows.append([name, d.get("label") or "-", f"{sum(r['passed'] for r in graded)}/{len(graded)}",
                     f"{rate([r['passed'] for r in graded]):.0f}%", sum(r["status"] == "ERROR" for r in res),
                     f"${sum(r['cost_usd'] for r in res):.2f}", f"${statistics.mean(r['cost_usd'] for r in res):.3f}",
                     f"{statistics.mean(lat):.0f}s" if lat else "-"])
    md += ["## Runs", table(["results file", "label", "passed", "%", "crashed", "agent cost", "cost/case", "avg latency"], rows), ""]

    # 2. Per dimension and category, mean and min-max across repeats
    per_run_dim = []
    per_run_cat = []
    for _, d in runs:
        graded = [r for r in d["results"] if r["status"] != "ERROR"]
        dd, cc = defaultdict(list), defaultdict(list)
        for r in graded:
            for k, v in case_dims(r).items():
                dd[k].append(v)
            cc[r["category"]].append(r["passed"])
        per_run_dim.append({k: rate(v) for k, v in dd.items()})
        per_run_cat.append({k: rate(v) for k, v in cc.items()})

    def spread(per_run: list[dict], key: str) -> str:
        xs = [p[key] for p in per_run if key in p]
        if not xs:
            return "-"
        return f"{statistics.mean(xs):.0f}%" + (f" ({min(xs):.0f}-{max(xs):.0f})" if len(xs) > 1 else "")

    overall = [rate([r["passed"] for r in d["results"] if r["status"] != "ERROR"]) for _, d in runs]
    md += ["## Scores (code checks)", f"Overall case pass rate: **{statistics.mean(overall):.0f}%**"
           + (f" (min {min(overall):.0f}%, max {max(overall):.0f}%, spread {max(overall) - min(overall):.0f} points)"
              if len(runs) > 1 else ""), ""]
    md += [table(["dimension", "pass rate: mean (min-max across runs)"],
                 [[k, spread(per_run_dim, k)] for k in DIMS if any(k in p for p in per_run_dim)]), ""]
    cats = sorted({k for p in per_run_cat for k in p})
    md += [table(["category", "pass rate: mean (min-max)"], [[k, spread(per_run_cat, k)] for k in cats]), ""]

    # 3. Flaky cases
    if len(runs) > 1:
        status = defaultdict(list)
        for _, d in runs:
            for r in d["results"]:
                status[r["id"]].append(r["status"][0])
        flaky = {k: v for k, v in status.items() if len(set(v)) > 1}
        always = sorted(k for k, v in status.items() if set(v) == {"F"})
        md += ["## Run-to-run variation",
               f"{len(flaky)} of {len(status)} cases changed result between runs "
               f"(P = pass, F = fail, E = crashed):", ""]
        md += [table(["case", "results"], [[k, " ".join(v)] for k, v in sorted(flaky.items())]) if flaky else "(none)", ""]
        md += [f"Failed in every run: {', '.join(always) or 'none'}", ""]

    # 4. Judge
    if a.judged:
        j = regrade(json.loads(Path(a.judged).read_text(encoding="utf-8")))
        graded = [r for r in j["results"] if r["status"] != "ERROR"]
        jd = defaultdict(list)
        for r in graded:
            for c in r["checks"]:
                if c["check"].startswith("judge_"):
                    jd[c["dimension"]].append(c["passed"])
        jc = sum(r.get("judge_cost_usd", 0) for r in graded)
        md += ["## LLM judge (one run, re-graded)",
               f"`{Path(a.judged).name}`: {sum(r['passed'] for r in graded)}/{len(graded)} cases pass code checks AND judge "
               f"({rate([r['passed'] for r in graded]):.0f}%). Judge errors: {sum(1 for r in graded if r.get('judge_error'))}.", ""]
        md += [table(["dimension", "judge pass rate"], [[k, f"{rate(v):.0f}% ({sum(v)}/{len(v)})"] for k, v in sorted(jd.items())]), ""]
        md += [table(["dimension", "code + judge pass rate"],
                     [[k, f"{rate(v):.0f}%"] for k, v in
                      sorted({k: [case_dims(r).get(k) for r in graded if k in case_dims(r)] for k in DIMS}.items()) if v]), ""]

    # 5. Failure categories
    counts, examples = Counter(), defaultdict(set)
    sources = [d for _, d in runs] + ([regrade(json.loads(Path(a.judged).read_text(encoding="utf-8")))] if a.judged else [])
    for i, d in enumerate(sources):
        judged_file = bool(a.judged) and i == len(sources) - 1
        for r in d["results"]:
            if r["status"] == "ERROR":
                counts["Crashed run (infrastructure)"] += 1
                examples["Crashed run (infrastructure)"].add(r["id"])
                continue
            seen = set()
            for c in r["checks"]:
                if c["passed"]:
                    continue
                is_judge = c["check"].startswith("judge_")
                if judged_file != is_judge:  # code fails counted from the repeats, judge fails from the judged file
                    continue
                cat = CATEGORY.get(base(c["check"]), base(c["check"]))
                if cat not in seen:
                    seen.add(cat)
                    counts[cat] += 1
                    examples[cat].add(r["id"])
    n_case_runs = sum(len(d["results"]) for _, d in runs)
    md += ["## Failure categories",
           f"Counted per case-run ({n_case_runs} case-runs from code checks"
           + (f", plus {len(sources[-1]['results'])} judged reports" if a.judged else "") + "). "
           "A case-run counts once per category.", ""]
    md += [table(["category", "count", "cases"], [[k, v, ", ".join(sorted(examples[k]))] for k, v in counts.most_common()])
           if counts else "(no failures)", ""]

    # 6. Cost split and latency (all runs)
    all_rows = [r for _, d in runs for r in d["results"]]
    by_step, by_tok, n = cost_split(all_rows)
    tot = sum(by_step.values()) or 1
    md += ["## Cost split (agent only, all runs)", f"From {n} traces; average per case-run (one agent run on one question) ${tot / max(n, 1):.4f}.", ""]
    md += [table(["step type", "avg $ per case-run", "share"], [[k, f"${v / n:.4f}", f"{100 * v / tot:.0f}%"]
                                                         for k, v in sorted(by_step.items(), key=lambda x: -x[1])]), ""]
    tt = sum(by_tok.values()) or 1
    md += [table(["token type", "avg $ per case-run", "share"], [[k, f"${v / n:.4f}", f"{100 * v / tt:.0f}%"]
                                                          for k, v in sorted(by_tok.items(), key=lambda x: -x[1])]), ""]
    lat = sorted(r["latency_s"] or 0 for r in all_rows if r["status"] != "ERROR")
    if lat:
        q = statistics.quantiles(lat, n=10) if len(lat) >= 10 else [lat[-1]] * 9
        md += ["## Latency (agent, per case)", f"mean {statistics.mean(lat):.0f}s, median {statistics.median(lat):.0f}s, "
               f"p90 {q[8]:.0f}s, max {lat[-1]:.0f}s.", ""]

    text = "\n".join(md)
    print(text)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"\nSaved: {a.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
