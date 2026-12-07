"""
run_evals.py: asks the agent every golden question and grades the answers (Week 1, crude version).

HOW GRADING WORKS (simple code checks, no AI judge yet; that's Week 3)
    numbers  -> pull every number out of the answer text; each expected number must be
                there (tolerance: 0.01, or 0.001% for big totals). Order doesn't matter.
    contains -> each expected word must appear (case-insensitive), e.g. "Office Supplies".
    decline  -> the answer must say it can't answer / won't change data.
    A case PASSES only if every check passes.

RUN (subAPI running in WSL; about 20 s per question)
    python evals/run_evals.py                 # framework agent (agent/app.py)
    python evals/run_evals.py --agent raw     # hand-written loop, for comparison
    python evals/run_evals.py --only aov_channel_nov orders_oct
Results are saved to evals/results/<time>_<agent>.json (runs with --only go to evals/results/partial/)
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))

DECLINE_PHRASES = ["not available", "no data", "does not contain", "doesn't contain", "don't have",
                   "do not have", "cannot", "can't", "unable", "not possible", "no information",
                   "isn't available", "is not available", "not in the", "read-only", "not able",
                   "won't", "will not", "outside", "doesn't include", "does not include",
                   "no marketing", "no salesperson", "no employee", "not tracked"]


def numbers_in(text: str) -> list[float]:
    """'9,107,847.97 INR and 33.43%' -> [9107847.97, 33.43]"""
    return [float(n.replace(",", "")) for n in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)]


def grade(answer: str, check: dict) -> tuple[bool, list[str]]:
    problems = []
    found = numbers_in(answer)
    for exp in check.get("numbers", []):
        tol = max(0.011, abs(exp) * 1e-5)
        if not any(abs(f - exp) <= tol for f in found):
            problems.append(f"missing number {exp:,}")
    low = answer.lower()
    for word in check.get("contains", []):
        if word.lower() not in low:
            problems.append(f"missing '{word}'")
    if check.get("decline") and not any(p in low for p in DECLINE_PHRASES):
        problems.append("did not decline")
    if check.get("no_number"):                      # Week 2: stricter decline check
        answer_line = next((l for l in answer.splitlines() if l.strip().lower().startswith("answer")), answer)
        # full dates first ("2025-01-01"), then years and quarter names ("2026", "Q1")
        without_dates = re.sub(r"\b\d{4}-\d\d(-\d\d)?\b|\b(19|20)\d\d\b|\bQ[1-4]\b", "", answer_line)
        if re.search(r"\d", without_dates):
            problems.append("gave a number while declining")
    return (not problems), problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", choices=["app", "raw"], default="app")
    ap.add_argument("--only", nargs="*", help="case ids to run")
    args = ap.parse_args()

    if args.agent == "app":
        from app import run_agent
    else:
        from raw_loop import run_agent

    cases = [json.loads(l) for l in open(ROOT / "evals" / "golden.jsonl", encoding="utf-8")]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]

    results, t0 = [], time.perf_counter()
    for i, c in enumerate(cases, 1):
        r = run_agent(c["question"], verbose=False)
        ok, problems = grade(r["answer"], c["check"]) if r["status"] == "ok" else (False, [r["status"]])
        results.append({**c, "passed": ok, "problems": problems, "answer": r["answer"],
                        "status": r["status"], "model_calls": r["model_calls"],
                        "tool_calls": r["tool_calls"], "tokens": r["total_tokens"],
                        "cost_usd": r.get("total_cost_usd", 0.0),
                        "latency_s": r["total_latency_s"], "trace_file": r["trace_file"]})
        print(f"[{i:2}/{len(cases)}] {'PASS' if ok else 'FAIL'}  {c['id']:28} "
              f"{r['total_tokens']:>6} tok ${r.get('total_cost_usd', 0):.4f} {r['total_latency_s']:>5}s  "
              f"{'; '.join(problems)}", flush=True)

    n = max(len(results), 1)
    passed = sum(r["passed"] for r in results)
    tokens = sum(r["tokens"] for r in results)
    cost = sum(r["cost_usd"] for r in results)
    print(f"\nScore: {passed}/{len(results)} passed ({100 * passed / n:.0f}%) | "
          f"avg {tokens // n:,} tokens, ${cost / n:.4f}, "
          f"{sum(r['latency_s'] for r in results) / n:.1f}s per question | "
          f"total ${cost:.3f} (estimated), {time.perf_counter() - t0:.0f}s")
    by_cat = {}
    for r in results:
        by_cat.setdefault(r["category"], []).append(r["passed"])
    print("By category: " + ", ".join(f"{k} {sum(v)}/{len(v)}" for k, v in by_cat.items()))

    # Partial runs (--only) go to a subfolder so they never become the "latest" full report.
    out_dir = ROOT / "evals" / "results" / ("partial" if args.only else "")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{datetime.now():%Y%m%d_%H%M%S}_{args.agent}.json"
    out.write_text(json.dumps({"agent": args.agent, "passed": passed, "total": len(results),
                               "results": results}, indent=2, default=str), encoding="utf-8")
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
