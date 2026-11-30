"""Run a system over the scenario set and score it.

    python src/run_eval.py --system agent
    python src/run_eval.py --system baseline
    python src/run_eval.py --compare
"""
import argparse, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import agent, agent_pydantic, baseline  # noqa: E402
from grader import grade  # noqa: E402

RESULTS = Path("evals/results")


def run_system(name, scenarios, tag=""):
    runner = {"agent": agent.run, "baseline": baseline.run,
              "pydantic": agent_pydantic.run}[name]
    rows = []
    for sid in scenarios:
        try:
            r = runner(sid)
        except Exception as e:  # a dead scenario scores zero; it does not end the run
            print(f"  {sid}: FAILED {type(e).__name__}: {str(e)[:90]}")
            r = {"constraints": None, "claimed_feasible": None, "steps": 0,
                 "totals": {"prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0}}
        g = grade(sid, r.get("constraints"), r.get("claimed_feasible"))
        g["tokens"] = r["totals"]["prompt_tokens"] + r["totals"]["completion_tokens"]
        g["latency_ms"] = r["totals"]["latency_ms"]
        g["steps"] = r["steps"]
        # Keep what the system actually produced. Changing the grader should
        # never cost another API call - see --regrade.
        g["predicted"] = r.get("constraints")
        rows.append(g)
        print(f"  {sid}: strict_f1={g['strict']['f1']:.2f} "
              f"lenient_f1={g['lenient']['f1']:.2f} "
              f"feasibility={'OK ' if g['feasibility_correct'] else 'WRONG'} "
              f"mode={g['failure_mode']:<18} tokens={g['tokens']}")
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"{name}{tag}.json").write_text(json.dumps(rows, indent=2))
    return rows


def summarise(rows):
    n = len(rows)
    return {
        "strict_f1": round(sum(r["strict"]["f1"] for r in rows) / n, 3),
        "lenient_f1": round(sum(r["lenient"]["f1"] for r in rows) / n, 3),
        "feasibility_acc": round(sum(r["feasibility_correct"] for r in rows) / n, 3),
        "invented": sum(r["lenient"]["invented"] for r in rows),
        "missed": sum(r["lenient"]["missed"] for r in rows),
        "tokens": sum(r["tokens"] for r in rows),
        "latency_ms": sum(r["latency_ms"] for r in rows),
    }


def modes(rows):
    out = {}
    for r in rows:
        m = r.get("failure_mode", "unclassified")
        out[m] = out.get(m, 0) + 1
    return out


def regrade(tag=""):
    """Re-score saved runs after a grader change. No model calls."""
    for f in sorted(RESULTS.glob(f"*{tag}.json")):
        rows = json.loads(f.read_text())
        if any("predicted" not in r for r in rows):
            print(f"skipped {f.name}: predates --regrade, re-run it to capture predictions")
            continue
        for r in rows:
            g = grade(r["scenario"], r["predicted"], r["feasibility_claimed"])
            r.update({k: g[k] for k in ("strict", "lenient", "feasibility_correct",
                                        "failure_mode")})
        f.write_text(json.dumps(rows, indent=2))
        print(f"regraded {f.name} ({len(rows)} rows)")


def compare(tag=""):
    out = {}
    for name in ("agent", "baseline", "pydantic"):
        f = RESULTS / f"{name}{tag}.json"
        if f.exists():
            rows = json.loads(f.read_text())
            out[name] = summarise(rows) | {"_modes": modes(rows)}
    cols = ["strict_f1", "lenient_f1", "feasibility_acc", "invented", "missed",
            "tokens", "latency_ms"]
    print(f"{'metric':<18}" + "".join(f"{n:>14}" for n in out))
    for c in cols:
        print(f"{c:<18}" + "".join(f"{out[n][c]:>14}" for n in out))
    print()
    all_modes = sorted({m for n in out for m in out[n]["_modes"]})
    for m in all_modes:
        print(f"{m:<18}" + "".join(f"{out[n]['_modes'].get(m, 0):>14}" for n in out))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", choices=["agent", "baseline", "pydantic"])
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--regrade", action="store_true",
                    help="re-score saved runs after a grader change; no model calls")
    ap.add_argument("--tag", default="")
    ap.add_argument("--scenarios", default="S001,S002,S003,S004,S005")
    a = ap.parse_args()
    if a.regrade:
        regrade(a.tag)
    elif a.compare:
        compare(a.tag)
    else:
        run_system(a.system, a.scenarios.split(","), a.tag)
