"""
trace_stats.py: looks inside the traces of an eval run to find problems that PASS/FAIL hides (Week 2).

WHY
    A case can PASS and still be unhealthy: the agent hit a tool error and recovered, the framework
    rejected bad arguments, it repeated the same call, or it took many steps. These are the
    playbook's failure types, counted per question, plus cost and time.

FAILURE TYPES COUNTED (per question)
    tool_error   a tool returned an error (wrong table/column/metric name, bad SQL...)
    bad_args     the framework rejected Claude's tool arguments (tool_retry events)
    repeated     the same tool with the same arguments called more than once (loop smell)
    many_steps   more than 5 Claude calls for one question
    gave_up      the run stopped without an answer (max_steps / model_error)
    (wrong answer / made-up number is what run_evals.py's PASS/FAIL already checks)

RUN
    python evals/trace_stats.py                      # latest report in evals/results/
    python evals/trace_stats.py <report.json>
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))
from pricing import USD_TO_INR, cost_usd  # noqa: E402

RESULTS = ROOT / "evals" / "results"


def analyse(trace_path: Path) -> dict:
    events = [json.loads(line) for line in open(trace_path, encoding="utf-8")]
    model = next((e.get("model") for e in events if e["event"] == "run_start"), None)
    calls = [e for e in events if e["event"] == "model_call"]
    tools = [e for e in events if e["event"] == "tool_call"]
    end = next((e for e in events if e["event"] == "run_end"), {})
    seen = Counter(json.dumps([t["tool"], t.get("arguments")], sort_keys=True) for t in tools)
    cost = sum(c["cost_usd"] if "cost_usd" in c else
               cost_usd(model, c.get("usage", {}).get("prompt_tokens"),
                        c.get("usage", {}).get("completion_tokens")) for c in calls)
    model_s = sum(c.get("latency_s") or 0 for c in calls if not isinstance(c.get("latency_s"), str))
    return {
        "steps": len(calls),
        "cost": cost,
        "model_s": model_s,
        "biggest_step_tokens": max((c.get("usage", {}).get("total_tokens", 0) for c in calls), default=0),
        "tool_error": [f"{t['tool']}: {t['error'][:60]}" for t in tools if t.get("error")],
        "bad_args": sum(e["event"] == "tool_retry" for e in events),
        "repeated": sum(n - 1 for n in seen.values() if n > 1),
        "many_steps": len(calls) > 5,
        "gave_up": end.get("status") not in (None, "ok"),
    }


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else max(RESULTS.glob("*.json"), key=lambda p: p.name)
    report = json.loads(path.read_text(encoding="utf-8"))
    print(f"Report: {path.name}\n")
    print(f"{'case':28} {'result':6} {'steps':>5} {'cost $':>8} {'secs':>6} {'max tok/step':>12}  problems")
    rows, totals = [], Counter()
    for r in report["results"]:
        a = analyse(Path(r["trace_file"]))
        rows.append(a)
        probs = []
        if a["tool_error"]:
            probs.append("tool_error: " + " | ".join(a["tool_error"]))
        for k in ("bad_args", "repeated"):
            if a[k]:
                probs.append(f"{k} x{a[k]}")
        for k in ("many_steps", "gave_up"):
            if a[k]:
                probs.append(k)
        totals.update({"tool_error": bool(a["tool_error"]), "bad_args": bool(a["bad_args"]),
                       "repeated": bool(a["repeated"]), "many_steps": a["many_steps"],
                       "gave_up": a["gave_up"], "wrong_answer": not r["passed"]})
        print(f"{r['id']:28} {'PASS' if r['passed'] else 'FAIL':6} {a['steps']:>5} {a['cost']:>8.4f} "
              f"{r['latency_s']:>6} {a['biggest_step_tokens']:>12}  {'; '.join(probs)}")
    n = max(len(rows), 1)
    cost = sum(a["cost"] for a in rows)
    secs = sum(r["latency_s"] for r in report["results"])
    model_s = sum(a["model_s"] for a in rows)
    print(f"\nQuestions: {len(rows)} | avg {sum(a['steps'] for a in rows) / n:.1f} Claude calls | "
          f"avg ${cost / n:.4f} (≈ ₹{cost / n * USD_TO_INR:.2f}) | avg {secs / n:.1f}s | "
          f"Claude = {100 * model_s / max(secs, 1e-9):.0f}% of time")
    print(f"Whole run: ${cost:.3f} estimated at API list price (≈ ₹{cost * USD_TO_INR:.0f})")
    print("Questions affected by each failure type: " +
          ", ".join(f"{k} {totals[k]}" for k in
                    ("wrong_answer", "tool_error", "bad_args", "repeated", "many_steps", "gave_up")))


if __name__ == "__main__":
    main()
