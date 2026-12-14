r"""Turn saved eval results into a readable report (Week 3, Wednesday and Thursday).

  .venv\Scripts\python -m evals.report evals\results\<file>.json              # one run (or --repeat N)
  .venv\Scripts\python -m evals.report A.json --compare B.json                # before (A) vs after (B)

For a --repeat N file every repeat is scored separately, so the report shows how much each
dimension moves between runs of the SAME agent (mean, min-max, standard deviation). A change
is only worth believing if it moves a score by more than that noise.
"""
import argparse
import json
import statistics as st
import sys
from pathlib import Path

from evals.run_evals import DIMENSIONS, dimension_results, dimension_scores, summarize

JUDGE = ("faithful", "helpful", "clear")


def load(path: str) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def code_only(data: dict) -> dict:
    """A copy with the LLM-judge checks removed, so judged and unjudged runs compare fairly."""
    out = {**data, "summary": {k: v for k, v in data["summary"].items() if k != "judge"}, "results": []}
    for r in data["results"]:
        keep = [(c, d) for c, d in zip(r["checks"], r["check_dims"]) if not c[0].startswith("judge: ")]
        checks = [c for c, _ in keep]
        rr = {**r, "checks": checks, "check_dims": [d for _, d in keep], "passed": all(ok for _, ok, _ in checks),
              "dimensions": dimension_results(checks, [d for _, d in keep])}
        rr.pop("judge", None)
        out["results"].append(rr)
    return out


def runs(data: dict) -> list[list[dict]]:
    """Split a results file into its repeats (ids look like 'case#2' when --repeat > 1)."""
    by: dict[str, list[dict]] = {}
    for r in data["results"]:
        by.setdefault(r["id"].split("#")[1] if "#" in r["id"] else "1", []).append(r)
    return [by[k] for k in sorted(by)]


def pct(x) -> str:
    return "–" if x is None else f"{x:.0%}"


def stats(values: list[float]) -> dict:
    return {"mean": st.mean(values), "min": min(values), "max": max(values),
            "sd": st.pstdev(values) if len(values) > 1 else 0.0}


def scores(data: dict) -> dict:
    """Per dimension (+ overall pass, judge criteria, cost, latency): the stats across repeats."""
    rs = runs(data)
    out: dict[str, dict] = {}
    for d in DIMENSIONS:
        vals = [dimension_scores(run).get(d, {}).get("score") for run in rs]
        if all(v is not None for v in vals):
            out[d] = stats(vals)
    out["all checks pass"] = stats([summarize(run)["pass_rate"] for run in rs])
    if all("judge" in r for r in data["results"]):
        for c in JUDGE:
            out[f"judge: {c}"] = stats([sum(r["judge"][c]["verdict"] == "PASS" for r in run) / len(run) for run in rs])
    lat = [r["totals"]["latency_ms"] / 1000 for r in data["results"]]
    cost = [r["totals"]["cost_usd"] for r in data["results"]]
    out["_cost"] = {"avg": st.mean(cost), "median": st.median(cost), "p95": sorted(cost)[int(0.95 * (len(cost) - 1))],
                    "total": sum(cost)}
    out["_latency"] = {"avg": st.mean(lat), "median": st.median(lat), "p95": sorted(lat)[int(0.95 * (len(lat) - 1))]}
    out["_n"] = {"runs": len(rs), "cases": len(rs[0])}
    return out


def report(path: str, only_code: bool = False) -> str:
    data = code_only(load(path)) if only_code else load(path)
    s = scores(data)
    n = s["_n"]
    lines = [f"## {Path(path).name}", "",
             f"Model `{data.get('model')}` · split `{data.get('split', 'all')}` · {n['cases']} cases × {n['runs']} run(s)"
             + (f" · **weakened: {', '.join(data['weaken'])}**" if data.get("weaken") else "")
             + (" · code checks only (LLM judge left out)" if only_code else ""), "",
             "| Dimension | Mean | Min–max across runs | Std dev |", "|---|---|---|---|"]
    for k, v in s.items():
        if not k.startswith("_"):
            lines.append(f"| {k} | **{pct(v['mean'])}** | {pct(v['min'])}–{pct(v['max'])} | {v['sd'] * 100:.1f} pts |")
    c, lt = s["_cost"], s["_latency"]
    lines += ["", f"Cost per case: avg ${c['avg']:.4f}, median ${c['median']:.4f}, p95 ${c['p95']:.4f} "
                  f"(agent only, total ${c['total']:.2f}) · Latency: avg {lt['avg']:.1f} s, median {lt['median']:.1f} s, "
                  f"p95 {lt['p95']:.1f} s"]
    if j := data["summary"].get("judge"):
        lines.append(f"Judge: `{j['model']}`, rubric {j['rubric']}, ${j['cost_usd']:.2f} for this file.")
    if cons := data["summary"].get("consistency"):
        ok = sum(r["consistent"] for r in cons)
        lines.append(f"Consistency: {ok}/{len(cons)} cases behaved the same in every run.")
    fails: dict[str, list[str]] = {}
    for r in data["results"]:
        for (name, ok, _), d in zip(r["checks"], r["check_dims"]):
            if not ok:
                fails.setdefault(r["id"].split("#")[0], []).append(f"{d}: {name}")
    if fails:
        lines += ["", "Failed checks (case: dimension: check, all runs):", ""]
        for cid, fs in sorted(fails.items()):
            uniq = sorted(set(fs), key=fs.index)
            lines.append(f"- `{cid}`: " + "; ".join(f"{f} ×{fs.count(f)}" if fs.count(f) > 1 else f for f in uniq))
    return "\n".join(lines)


def compare(a: str, b: str, only_code: bool = False) -> str:
    la, lb = load(a), load(b)
    if only_code:
        la, lb = code_only(la), code_only(lb)
    sa, sb = scores(la), scores(lb)
    lines = [f"| Dimension | Before ({Path(a).name}) | After ({Path(b).name}) | Change |", "|---|---|---|---|"]
    for k in sa:
        if k.startswith("_") or k not in sb:
            continue
        delta = (sb[k]["mean"] - sa[k]["mean"]) * 100
        lines.append(f"| {k} | {pct(sa[k]['mean'])} | {pct(sb[k]['mean'])} | {delta:+.1f} pts |")
    lines.append(f"| cost per case | ${sa['_cost']['avg']:.4f} | ${sb['_cost']['avg']:.4f} | "
                 f"{(sb['_cost']['avg'] / sa['_cost']['avg'] - 1) * 100:+.0f}% |")
    lines.append(f"| latency per case | {sa['_latency']['avg']:.1f} s | {sb['_latency']['avg']:.1f} s | "
                 f"{sb['_latency']['avg'] - sa['_latency']['avg']:+.1f} s |")
    return "\n".join(lines)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Eval report: scores per dimension, variance, cost, latency")
    p.add_argument("files", nargs="+")
    p.add_argument("--compare", help="a second results file: print a before/after table")
    p.add_argument("--code-only", action="store_true", help="leave out the LLM-judge checks (fair vs unjudged runs)")
    a = p.parse_args(argv)
    if a.compare:
        print(compare(a.files[0], a.compare, a.code_only))
        return 0
    print("\n\n".join(report(f, a.code_only) for f in a.files))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
