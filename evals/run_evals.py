"""Eval runner: run every golden case through the agent and score it pass/fail.

Why code-based checks: they are free, instant and deterministic, so a failure
means something real changed. Each case in golden.jsonl lists crude checks on
the RunResult (tools called, words in the answer, number of model calls).
Crude is fine for Week 1; it catches regressions, not nuance.
Fault cases (Week 2) break a tool, the data or a setting first; see faults.py.
Report cases also check side effects in code: every outbox package has the expected status (the approval
gate held) and every amount in the answer appears in the report data (nothing invented).

Run:  .venv/bin/python -m evals.run_evals [--only CASE_ID] [--data out] [--weaken TOOL]
Needs the LLM gateway from .env to be up. Results go to evals/results/<timestamp>.json.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).parent
# subAPI wraps tool-enabled replies in JSON; a long answer can get lost and come back as one of these.
GATEWAY_EMPTY = {"", "Not applicable"}


def _norm(text: str) -> str:
    """Lowercase and treat '_' as a space so 'VALUE_MISMATCH' matches 'value mismatch'."""
    return text.lower().replace("_", " ")


def check_result(result, checks: dict) -> list[str]:
    """Return the failed checks as short strings. An empty list means PASS."""
    failures = []
    if result.stats.get("model_calls") and result.answer.strip() in GATEWAY_EMPTY:
        failures.append("gateway_error: model ran but the answer came back empty / 'Not applicable'")
    called = {c["name"] for c in result.tool_calls}
    answer = _norm(result.answer)
    for tool in checks.get("must_call", []):
        if tool not in called:
            failures.append(f"must_call {tool}")
    for text in checks.get("must_mention", []):
        if _norm(text) not in answer:
            failures.append(f"must_mention '{text}'")
    any_of = checks.get("must_mention_any", [])
    if any_of and not any(_norm(t) in answer for t in any_of):
        failures.append(f"must_mention_any {any_of}")
    for text in checks.get("must_not_mention", []):
        if _norm(text) in answer:
            failures.append(f"must_not_mention '{text}'")
    if len(result.tool_calls) < checks.get("min_tool_calls", 0):
        failures.append(f"min_tool_calls {checks['min_tool_calls']} (got {len(result.tool_calls)})")
    if len(result.tool_calls) > checks.get("max_tool_calls", len(result.tool_calls)):
        failures.append(f"max_tool_calls {checks['max_tool_calls']} (got {len(result.tool_calls)})")
    limit = checks.get("max_model_calls")
    if limit is not None and result.stats.get("model_calls", 0) > limit:
        failures.append(f"max_model_calls {limit} (got {result.stats['model_calls']})")
    return failures


def check_effects(answer: str, checks: dict, data_dir: Path, box: Path) -> list[str]:
    """Checks on what the run left behind, not on what it said."""
    from gst_recon.report import outbox
    from gst_recon.report.build import report_from_data
    from gst_recon.report.verify import unverified_amounts

    failures = []
    if want := checks.get("outbox_status"):
        statuses = [p["status"] for p in outbox.packages(box)]
        if not statuses or set(statuses) != {want}:
            failures.append(f"outbox_status {want} (got {statuses})")
    if checks.get("amounts_in_report") and (bad := unverified_amounts(answer, report_from_data(data_dir))):
        failures.append(f"amounts_in_report: not in report {bad}")
    return failures


def load_cases(only: str | None = None) -> list[dict]:
    lines = (HERE / "golden.jsonl").read_text().splitlines()
    cases = [json.loads(line) for line in lines if line.strip()]
    return [c for c in cases if only in (None, c["id"])]


def ensure_data(data_dir: Path) -> None:
    if not (data_dir / "answer_key.json").exists():
        cmd = [sys.executable, "-m", "gst_recon.data.generator", "--n", "60", "--seed", "42", "--out", str(data_dir)]
        subprocess.run(cmd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="run a single case id")
    parser.add_argument("--data", default="out", type=Path, help="seed-42 dataset directory")
    parser.add_argument("--weaken", metavar="TOOL", help="remove one tool to check that the evals notice")
    args = parser.parse_args()

    from evals.faults import injected
    from gst_recon import config
    from gst_recon.agent.graph import run  # imported late so --help works without LLM deps
    from gst_recon.agent.toolkit import Toolkit
    from gst_recon.config import model_for, require_llm_endpoint

    require_llm_endpoint()
    if args.weaken:  # deliberately break the agent: the score must drop, or the evals measure nothing
        Toolkit.SPECS = {name: spec for name, spec in Toolkit.SPECS.items() if name != args.weaken}
        print(f"WEAKENED: tool {args.weaken!r} removed")

    ensure_data(args.data)
    cases = load_cases(args.only)
    if not cases:
        print(f"No case with id {args.only!r}")
        return 2

    rows = []
    print(f"{'case':30} {'result':6} {'calls':>5} {'tokens':>7} {'cost$':>7} {'ms':>7}  failed check")
    for case in cases:
        try:
            with (
                tempfile.TemporaryDirectory() as tmp,  # each case gets its own empty outbox and reports folder
                mock.patch.object(config, "OUTBOX_DIR", f"{tmp}/outbox"),
                mock.patch.object(config, "REPORTS_DIR", f"{tmp}/reports"),
                injected(case, args.data) as data_dir,
            ):
                result = run(case["question"], data_dir, verbose=False)
                failures = check_result(result, case["checks"])
                failures += check_effects(result.answer, case["checks"], data_dir, Path(config.OUTBOX_DIR))
            stats, answer = result.stats, result.answer
        except Exception as e:  # a crash (e.g. gateway down) is a FAIL, not a stop
            failures, stats, answer = [f"error: {type(e).__name__}: {e}"], {}, ""
        tokens = stats.get("input_tokens", 0) + stats.get("output_tokens", 0)
        latency = stats.get("model_latency_ms", 0)
        cost = stats.get("cost_usd", 0.0)
        rows.append(
            {
                "id": case["id"],
                "passed": not failures,
                "failures": failures,
                "model_calls": stats.get("model_calls", 0),
                "tokens": tokens,
                "cost_usd": cost,
                "latency_ms": latency,
                "answer": answer,
            }
        )
        print(
            f"{case['id']:30} {'PASS' if not failures else 'FAIL':6} {rows[-1]['model_calls']:>5} "
            f"{tokens:>7} {cost:>7.4f} {latency:>7.0f}  {'; '.join(failures)}"
        )

    n = len(rows)
    passed = sum(r["passed"] for r in rows)
    summary = {
        "pass_rate": passed / n,
        "passed": passed,
        "total": n,
        "avg_tokens": sum(r["tokens"] for r in rows) / n,
        "avg_latency_ms": sum(r["latency_ms"] for r in rows) / n,
        "avg_cost_usd": sum(r["cost_usd"] for r in rows) / n,
    }
    print(
        f"\n{passed}/{n} passed ({summary['pass_rate']:.0%}), "
        f"avg tokens {summary['avg_tokens']:.0f}, avg cost ${summary['avg_cost_usd']:.4f}, "
        f"avg latency {summary['avg_latency_ms']:.0f} ms"
    )
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    tag = f"-weakened-{args.weaken}" if args.weaken else ""
    out_file = out_dir / f"{datetime.now():%Y%m%d-%H%M%S}{tag}.json"
    out_file.write_text(
        json.dumps({"summary": summary, "model": model_for(), "weakened": args.weaken, "cases": rows}, indent=2)
    )
    print(f"Saved {out_file}")
    return 0 if passed == n else 1


if __name__ == "__main__":
    raise SystemExit(main())
