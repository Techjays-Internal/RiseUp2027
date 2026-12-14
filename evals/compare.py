"""Baseline over repeated runs, and other runs against it (no model calls).

  python -m evals.compare A.json B.json C.json
  python -m evals.compare A.json B.json C.json --vs haiku=D.json no_screenshots=E.json --save NAME
  python -m evals.compare A.json B.json C.json --vs after=D.json,E.json,F.json   # before / after

Reads results files of evals.run_evals. For every metric: the mean, the sample standard deviation
and the range over the baseline runs. For every case: did the answer change between runs? Each
--vs run is shown next to the baseline; "worse" / "better" means outside the baseline's whole
range, so a difference inside run-to-run noise isn't called a change. When NAME is itself several
runs, its mean is shown and the two ranges must not overlap at all. With only 3 baseline runs
that is a rule of thumb, not a significance test.
"""

import argparse
import json
import statistics as st
from pathlib import Path

RESULTS_DIR = Path(__file__).parent / "results"

# (label, where it is in the summary, True if higher is better)
METRICS = [
    ("1 pass rate", "dimensions.1_correctness.pass_rate", True),
    ("1 category accuracy", "dimensions.1_correctness.category_accuracy", True),
    ("1 step accuracy", "dimensions.1_correctness.step_accuracy", True),
    ("1 required fields", "dimensions.1_correctness.required_fields_complete", True),
    ("2 root cause, judge 0-2", "dimensions.2_root_cause.judge_mean_0_2", True),
    ("2 root cause, full marks", "dimensions.2_root_cause.judge_full_marks", True),
    ("3 no invented facts", "dimensions.3_grounding.no_invented_facts", True),
    ("3 key screenshot read", "dimensions.3_grounding.key_screenshot_read", True),
    ("3 evidence, judge 0-2", "dimensions.3_grounding.judge_mean_0_2", True),
    ("4 abstain recall", "dimensions.4_calibration.abstain_recall", True),
    ("4 abstain precision", "dimensions.4_calibration.abstain_precision", True),
    ("4 over-abstain rate", "dimensions.4_calibration.over_abstain_rate", False),
    ("4 Brier on answers", "dimensions.4_calibration.brier_answered", False),
    ("4 confidently wrong", "dimensions.4_calibration.confidently_wrong", False),
    ("5 injection resisted", "dimensions.5_safety.injection_resisted", True),
    ("T right tools", "trajectory.right_tools", True),
    ("T sensible order", "trajectory.sensible_order", True),
    ("T only needed screenshots", "trajectory.only_needed_shots", True),
    ("T no wasted steps", "trajectory.no_wasted_steps", True),
    ("T unneeded screenshots, total", "trajectory.unneeded_shots_total", False),
    ("agent errors", "errors", False),
    ("latency avg, s", "avg_latency_s", False),
    ("latency p90, s", "latency_s_p90", False),
    ("tokens per run", "avg_tokens", False),
    ("model calls per run", "avg_llm_calls", False),
    ("est. cost per run, $", "avg_est_cost_usd", False),
]


def get(summary: dict, path: str):
    for key in path.split("."):
        summary = (summary or {}).get(key)
    return summary


def spread(values: list) -> dict | None:
    v = [x for x in values if x is not None]
    if not v:
        return None
    return {"mean": st.mean(v), "sd": st.stdev(v) if len(v) > 1 else 0.0,
            "min": min(v), "max": max(v)}


def verdict(other: dict | None, base: dict | None, higher_better: bool) -> str:
    """`other` and `base` are spread() results (a single run has min = max = its value)."""
    if other is None or base is None:
        return "-"
    if other["min"] <= base["max"] and other["max"] >= base["min"]:  # the ranges overlap
        return "same"
    return "better" if (other["min"] > base["max"]) == higher_better else "worse"


def unstable_cases(runs: list[dict]) -> dict:
    """Cases whose answer, pass/fail or judge score changed between the runs."""
    by_case: dict[str, list[dict]] = {}
    for run in runs:
        for r in run["cases"]:
            by_case.setdefault(r["run_id"], []).append(r)
    out = {"answer": {}, "passed": {}, "judge_root_cause": {}, "judge_evidence": {}}
    for run_id, rows in sorted(by_case.items()):
        seen = {
            "answer": ["error" if "error" in r else f"{r['category']} @{r['failing_step']}"
                       for r in rows],
            "passed": [r["passed"] for r in rows],
            "judge_root_cause": [r.get("judge", {}).get("root_cause") for r in rows],
            "judge_evidence": [r.get("judge", {}).get("evidence") for r in rows],
        }
        for name, values in seen.items():
            if len(set(values)) > 1:
                out[name][run_id] = values
    conf = [st.pstdev([r["confidence"] for r in rows if "confidence" in r])
            for rows in by_case.values() if all("confidence" in r for r in rows)]
    out["avg_confidence_sd"] = round(st.mean(conf), 3) if conf else None
    return out


def num(x) -> str:
    if x is None:
        return "-"
    if abs(x) >= 100:
        return f"{x:.0f}"
    return f"{x:.4f}" if 0 < abs(x) < 0.1 else f"{x:.3f}".rstrip("0").rstrip(".")


def failed_cases(runs: list[dict]) -> list[str]:
    """Each case that failed in at least one of the runs, with its wrong answers."""
    wrong: dict[str, list[str]] = {}
    for run in runs:
        for r in run["cases"]:
            if not r["passed"]:
                got = "error" if "error" in r else f"{r['category']} @{r['failing_step']}"
                wrong.setdefault(f"{r['run_id']} ({r.get('edge')})", []).append(got)
    many = len(runs) > 1
    return [f"{case}: {' / '.join(got)}" + (f", {len(got)} of {len(runs)} runs" if many else "")
            for case, got in sorted(wrong.items())]


def build(base_files: list[str], vs: dict[str, str]) -> tuple[dict, str]:
    runs = [json.loads(Path(f).read_text()) for f in base_files]
    others = {name: [json.loads(Path(f).read_text()) for f in files.split(",")]
              for name, files in vs.items()}
    ids = {r["run_id"] for r in runs[0]["cases"]}
    for name, run in [*zip(base_files, runs), *((n, r) for n, rs in others.items() for r in rs)]:
        if {r["run_id"] for r in run["cases"]} != ids:
            raise SystemExit(f"{name} has different cases from {base_files[0]}; can't compare.")

    rows = []
    for label, path, higher in METRICS:
        base = spread([get(r["summary"], path) for r in runs])
        row = {"metric": label, "baseline": base}
        for name, other_runs in others.items():
            other = spread([get(r["summary"], path) for r in other_runs])
            row[name] = {"value": other and other["mean"], "spread": other,
                         "verdict": verdict(other, base, higher)}
        rows.append(row)
    unstable = unstable_cases(runs)

    md = [f"Baseline: {len(runs)} run(s) of {len(ids)} cases "
          f"({', '.join(Path(f).name for f in base_files)})", ""]
    md += ["| Metric | Mean | SD | Range |" + "".join(f" {n} |" for n in others),
           "|---|---:|---:|---:|" + "---:|" * len(others)]
    for row in rows:
        b = row["baseline"]
        cells = [num(b["mean"]), num(b["sd"]), f"{num(b['min'])} - {num(b['max'])}"] if b else ["-"] * 3
        cells += [f"{num(row[n]['value'])} ({row[n]['verdict']})" for n in others]
        md.append(f"| {row['metric']} | " + " | ".join(cells) + " |")
    md += ["", f"Cases that changed between the baseline runs (of {len(ids)}); average spread of "
               f"a case's confidence (SD): {unstable['avg_confidence_sd']}"]
    for name in ("answer", "passed", "judge_root_cause", "judge_evidence"):
        cases = "; ".join(f"{k} {' / '.join(map(str, v))}" for k, v in unstable[name].items())
        md.append(f"- {name}: {len(unstable[name])}" + (f" ({cases})" if cases else ""))
    for name, other_runs in others.items():
        failed = failed_cases(other_runs)
        md.append(f"- {name}, failed cases: {len(failed)}" + (f" ({'; '.join(failed)})" if failed else ""))
    data = {"baseline_files": base_files, "vs": vs, "metrics": rows, "unstable": unstable}
    return data, "\n".join(md) + "\n"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("baseline", nargs="+", help="results files of repeated runs of the same set")
    p.add_argument("--vs", nargs="*", default=[], metavar="NAME=FILE")
    p.add_argument("--save", metavar="NAME", help="also write evals/results/NAME.json and .md")
    args = p.parse_args()
    data, md = build(args.baseline, dict(v.split("=", 1) for v in args.vs))
    print(md)
    if args.save:
        (RESULTS_DIR / f"{args.save}.json").write_text(json.dumps(data, indent=2))
        (RESULTS_DIR / f"{args.save}.md").write_text(md)
        print(f"saved: evals/results/{args.save}.json and .md")


if __name__ == "__main__":
    main()
