"""The baseline report: scores per dimension, cost and latency, and the gaps.

Week 3 asks for a baseline to improve against. This builds it from what is on
disk - saved eval results for the answers, saved traces for the money - and is
explicit about the part that is missing, because a baseline with an unmarked
hole in it is worse than no baseline: every later comparison inherits the hole
without knowing it.

    python src/evalreport.py
    python src/evalreport.py --dev      # dev split only

No model calls. Scores runs that were already made.

WHAT IS MISSING, AND WHY IT IS STATED RATHER THAN ESTIMATED

The gateway has refused connections since 2026-12-07. So:

  - 40 of the 52 scenarios have never been run by the agent. Their rows read
    "not run", not 0.0 and not the control's score.
  - Variance across repeat runs is unmeasured. Week 3 asks for three runs per
    case to size it; one run per case is what exists.
  - The judge's agreement with a human is unmeasured, so nothing the judge
    would score is reported here at all.

The ablation study (src/ablate.py) is the part of this week that did not need
the gateway, and it is where the evidence for the suite's sensitivity lives.
"""
import argparse
import collections
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import dimensions as D  # noqa: E402
import pricing  # noqa: E402

RESULTS = Path("evals/results")
CASES = Path("evals/cases.jsonl")
SPLIT = Path("evals/split.json")
OUT = RESULTS / "baseline_report.json"


def scored_runs():
    """Saved runs that kept their predictions, so they can be re-scored."""
    rows = []
    for f in sorted(RESULTS.glob("*.json")):
        if f.name in ("judge_agreement.json", "ablations.json",
                      "ablations_before.json", "baseline_report.json"):
            continue
        try:
            data = json.loads(f.read_text())
        except json.JSONDecodeError:
            continue
        if not isinstance(data, list):
            continue
        system = f.stem.split("_")[0]
        for r in data:
            if "predicted" not in r:
                continue
            rows.append((system, f.stem, r))
    return rows


def money():
    """Cost and latency per run, from the committed traces.

    Delegated to src/report.py rather than re-read here. The first version of
    this function read totals.cost_usd directly and reported "no costed
    traces" for the same 47 runs report.py prices at $0.1859 each - every one
    of them predates per-step cost, so the figure only exists if it is
    recomputed from tokens. Two cost numbers in one repository is a bug
    whichever of them is right.
    """
    import report
    runs = report.load_runs() or report.load_runs("evals/example-traces")
    costs = [r["cost_usd"] for r in runs if r["cost_usd"] is not None]
    lats = [r["latency_ms"] for r in runs if r["latency_ms"] is not None]
    bases = {r["cost_basis"] for r in runs}
    return len(runs), costs, lats, bases


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true")
    a = ap.parse_args()

    cases = [json.loads(l) for l in CASES.read_text(encoding="utf-8").splitlines()
             if l.strip()]
    scope_ids = None
    if a.dev:
        scope_ids = set(json.loads(SPLIT.read_text())["dev_scenarios"])
    in_scope = [c for c in cases
                if scope_ids is None or c["scenario"] in scope_ids]
    scope = "dev split" if a.dev else "full set"

    runs = scored_runs()
    by_system = collections.defaultdict(list)
    for system, _, r in runs:
        if scope_ids is not None and r["scenario"] not in scope_ids:
            continue
        by_system[system].append(r)

    print(f"Baseline report - {scope}: {len(in_scope)} cases\n")

    have = {r["scenario"] for rows in by_system.values() for r in rows}
    missing = sorted({c["scenario"] for c in in_scope} - have)

    print(f"{'system':<12}{'runs':>6}  " +
          "".join(f"{d[:12]:>14}" for d in D.DIMENSIONS) + f"{'overall':>10}")
    payload = {"scope": scope, "cases_in_scope": len(in_scope),
               "scenarios_never_run": missing, "systems": {}}

    for system in sorted(by_system):
        scored = []
        for r in by_system[system]:
            result = {"constraints": r.get("predicted"),
                      "claimed_feasible": r.get("feasibility_claimed"),
                      "final": r.get("final") or ""}
            scored.append(D.score_run(r["scenario"], result))
        agg = D.aggregate(scored)
        cells = []
        for d in D.DIMENSIONS:
            m = agg[d]["mean"]
            cells.append(f"{'  -  ' if m is None else f'{m:.3f}':>14}")
        o = agg["overall"]["mean"]
        print(f"{system:<12}{len(scored):>6}  " + "".join(cells) +
              (f"{o:>10.3f}" if o is not None else f"{'-':>10}"))
        payload["systems"][system] = {"n": len(scored), "scores": agg}

    # Per-dimension n, because a mean over 12 runs and a mean over 52 are not
    # the same kind of number and the table above cannot show the difference.
    print()
    for system in sorted(by_system):
        agg = payload["systems"][system]["scores"]
        ns = ", ".join(f"{d.split('_')[0]} n={agg[d]['n']}" for d in D.DIMENSIONS)
        print(f"  {system}: {ns}")

    n_traces, costs, lats, bases = money()
    print(f"\ncost and latency, from {n_traces} committed traces")
    if costs:
        print(f"  ${sum(costs)/len(costs):.4f} per run   "
              f"(${min(costs):.4f}-${max(costs):.4f}, n={len(costs)})"
              f"   basis: {'/'.join(sorted(bases))}")
    else:
        print("  no costed traces")
    if lats:
        print(f"  {sum(lats)/len(lats)/1000:.1f}s per run   "
              f"({min(lats)/1000:.1f}-{max(lats)/1000:.1f}s, n={len(lats)})")
    payload["cost_per_run"] = round(sum(costs) / len(costs), 6) if costs else None
    payload["latency_s_per_run"] = round(sum(lats) / len(lats) / 1000, 1) if lats else None
    payload["n_traces"] = n_traces
    payload["cost_basis"] = sorted(bases)

    print(f"\n{'-' * 72}")
    print(f"NOT MEASURED - {len(missing)} of {len(in_scope)} scenarios have "
          f"never been run by the agent.")
    if missing:
        print(f"  {', '.join(missing[:14])}{' ...' if len(missing) > 14 else ''}")
    print("Variance across repeat runs: unmeasured (needs the gateway; one run")
    print("per case is what exists). Judge agreement: unmeasured, so no")
    print("judge-scored number appears above.")
    print("\nThese rows are blank, not zero. A dimension with no runs behind it")
    print("is not a score of zero and must not be averaged as one.")

    OUT.write_text(json.dumps(payload, indent=2))
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
