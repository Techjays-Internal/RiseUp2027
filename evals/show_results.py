"""
show_results.py: prints a saved eval report (no model calls, instant; handy for demos).

RUN
    python evals/show_results.py                 # the most recent report in evals/results/
    python evals/show_results.py <report.json>   # a specific one
"""
import json
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"

path = Path(sys.argv[1]) if len(sys.argv) > 1 else max(RESULTS.glob("*.json"), key=lambda p: p.name)
d = json.loads(path.read_text(encoding="utf-8"))
print(f"Report: {path.name}   agent: {d['agent']}\n")
for i, r in enumerate(d["results"], 1):
    print(f"[{i:2}/{d['total']}] {'PASS' if r['passed'] else 'FAIL'}  {r['id']:28} {r['category']:15} "
          f"{r['tokens']:>6} tok {r['latency_s']:>6}s  {'; '.join(r['problems'])}")
n = max(d["total"], 1)
print(f"\nScore: {d['passed']}/{d['total']} ({100 * d['passed'] / n:.0f}%) | "
      f"avg {sum(r['tokens'] for r in d['results']) // n:,} tokens | "
      f"avg {sum(r['latency_s'] for r in d['results']) / n:.1f}s per question")
