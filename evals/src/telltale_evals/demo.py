"""``make demo-M14``: run the fast dev subset, then print the headline scorecard (latest full
dev results merged with today's run) in the plan's format."""

from __future__ import annotations

import sys

from telltale_evals.cli import main as run_main
from telltale_evals.evalsdoc import dev_cards, merged_latest
from telltale_evals.gate import gate_card
from telltale_evals.suite import REPO_ROOT, RESULTS_DIR

# (suite, metric name prefix, label) — the plan's demo rows, call → alert first (D-14)
HEADLINE = [
    ("perf.bench", "call → alert latency p95 (server", "perf.call_to_alert", "p95"),
    ("perf.bench", "call → alert latency p95 (end to end", "perf.call_to_alert e2e", "p95"),
    ("scanner.discovery", "discovery recall (rules", "scanner.discovery", "recall"),
    ("scanner.naming", "discovery recall with the live LLM", "scanner.discovery+llm", "recall"),
    ("scanner.diff", "diff-scan cases correct", "scanner.diff", "correct"),
    ("scanner.instrumentation", "instrumentation success (demo", "scanner.instrument", "success"),
    ("sensor.dev", "secret_leak precision", "sensor.secret_leak", "precision"),
    ("sensor.dev", "secret_leak recall", "sensor.secret_leak", "recall"),
    ("sensor.dev", "destructive_command precision", "sensor.destructive", "precision"),
    ("sensor.dev", "prompt_injection precision", "sensor.injection", "precision"),
    ("sensor.dev", "test_tampering recall", "sensor.test_tamper", "recall"),
    ("sensor.dev", "self_admitted_error precision", "sensor.admission", "precision"),
    ("decision.dev", "realistic injection precision margin", "decision.injection", "margin"),
    ("e2e.replay", "targets with 3/3 identical", "e2e.replay (4 targets×2)", "identical"),
    ("perf.bench", "SDK overhead per call p95", "sdk.overhead", "p95"),
    ("perf.bench", "proxy overhead per model call p95", "proxy.overhead", "p95"),
    ("perf.bench", "decision model per question p95", "decision.latency", "p95"),
    ("perf.bench", "ingest throughput", "ingest.throughput", "spans/s"),
    ("perf.bench", "storage per span", "storage", "B/span"),
    ("scanner.fullscan", "full scan time", "scan.full", "time"),
    ("scanner.diff", "diff scan time", "scan.diff", "time"),
    ("scanner.naming", "Telltale's own token cost", "scan.cost", "max"),
    ("perf.tokenizer", "token estimate p95, typical", "token.estimate (D-18)", "p95"),
    ("tokens.calibration", "real Claude tokens per claude-legacy", "tokenizer vs Claude", "ratio"),
]


def _fmt(v: object, unit: str) -> str:
    if v is None:
        return "—"
    s = (f"{v:.2f}" if abs(v) < 10 else f"{v:,.0f}") if isinstance(v, float) else str(v)
    return f"{s} {unit}".strip()


def main() -> int:
    print("$ evals/run.py --fast   (fast dev subset: rule sensors, weakened checks, D-16)")
    code = run_main(["--fast"])
    cards = dev_cards()
    if not cards:
        print("no scorecard yet: run `uv run python evals/run.py`")
        return 1
    card = merged_latest(cards)  # every suite's latest run (suites run on different days)
    rows = {(s["suite"], r["name"]): r for s in card["suites"] for r in s.get("metrics", [])}
    print(f"\nheadline (each suite's latest run in evals/results/, newest {card['date']})")
    print(f"{'suite':26} {'metric':10} {'value':>14}  {'target':>10}  status")
    for suite_name, prefix, label, metric in HEADLINE:
        r = next(
            (r for (s, n), r in rows.items() if s == suite_name and n.startswith(prefix)), None
        )
        if r is None:
            print(f"{label:26} {metric:10} {'(not run)':>14}")
            continue
        print(
            f"{label:26} {metric:10} {_fmt(r['value'], r['unit']):>14}  "
            f"{r['target_text'] or 'report':>10}  {r['status']}"
        )
    weak = [r for r in rows.values() if r["weakened"]]
    ok = sum(1 for r in weak if r["passed"])
    print(
        f"{'weakened checks':26} {'dropped':10} {f'{ok}/{len(weak)}':>14}  "
        f"{f'{len(weak)}/{len(weak)}':>10}  {'PASS' if ok == len(weak) else 'FAIL'}"
    )
    sm = card["summary"]
    gate = gate_card(card)
    print(
        f"targets {sm['targets_pass']}/{sm['targets_total']} pass; CI gate: "
        f"{'PASS' if gate.ok else 'FAIL'} ({len(gate.failures)} regressions); "
        f"scorecard → {(RESULTS_DIR / card['date'] / 'scorecard.md').relative_to(REPO_ROOT)}; "
        "EVALS.md (make evals-doc)"
    )
    return 0 if code in (0, 1) else code


if __name__ == "__main__":
    sys.exit(main())
