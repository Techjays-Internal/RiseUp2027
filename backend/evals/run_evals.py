"""Eval harness for the Territory Coverage Agent.

Default mode: fully offline/deterministic — no network, no API key needed.
  - Shortlist ordering is checked directly against shortlist.py's scoring
    (no LLM involved at all).
  - Decision routing (recommend vs hold) is checked by feeding the graph a
    canned, controlled ranking response at a known confidence, so the
    decide() threshold logic is tested in isolation from ranking quality.

`--live` mode: replaces the canned ranking with a real OpenAI call for every
case except "hold_on_low_confidence" (which specifically tests our own
decide() threshold against a contrived input, not model quality) — this is
the actual "does the model agree with the deterministically-correct answer"
pass. Requires a working OPENAI_API_KEY; not runnable from a sandbox that
blocks the OpenAI SDK's transport (see README).

Usage:
    python -m evals.run_evals            # offline, mocked
    python -m evals.run_evals --live      # live OpenAI scoring
    python -m evals.run_evals --json out.json
"""

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from app.coverage import graph as graph_module
from app.coverage.shortlist import build_shortlist

from .cases import CASES
from .fixtures import build_eval_db


def _golden_result(so_ids: list[str], top_confidence: float) -> dict:
    """Canned agentic result (shape matches agent_loop.run_agentic_rank) used in
    mocked mode to test the graph's decide/hold/fallback routing in isolation
    from live ranking quality."""
    ranking = []
    for i, so_id in enumerate(so_ids):
        confidence = top_confidence if i == 0 else max(0.05, top_confidence - 0.2 * (i + 1))
        ranking.append(
            {
                "so_id": so_id,
                "rank": i + 1,
                "confidence": round(confidence, 2),
                "rationale": f"Eval harness canned rationale for {so_id}.",
            }
        )
    trace = [{"step": 1, "type": "llm", "name": "mock", "tokens_in": 100, "tokens_out": 20, "latency_ms": 1, "summary": "final answer"}]
    return {"ranking": ranking, "trace": trace, "used_fallback": False}


def run_evals(live: bool = False) -> list[dict]:
    conn = build_eval_db()
    results = []

    for case in CASES:
        _, _, candidates = build_shortlist(conn, case.event_id)
        actual_order = [c.so_id for c in candidates]
        shortlist_ok = actual_order == case.expected_shortlist_order

        use_live = live and not case.always_mock
        if use_live:
            report = graph_module.run_coverage_agent(conn, case.event_id)
            if report.get("used_fallback_ranking"):
                # The live call didn't actually happen (gateway unreachable /
                # invalid key) and silently degraded to the deterministic
                # fallback — that's NOT a real model test, so don't let it
                # pass as one even if the fallback happens to agree.
                mode = "LIVE CALL FAILED — fell back to deterministic ranking, not a real model test"
            else:
                mode = "live OpenAI call"
        else:
            confidence = case.mock_confidence if case.mock_confidence is not None else 0.9
            mock = lambda conn, event_id, _ids=actual_order, _conf=confidence: _golden_result(_ids, _conf)
            with patch.object(graph_module, "run_agentic_rank", mock):
                report = graph_module.run_coverage_agent(conn, case.event_id)
            mode = f"mocked, confidence={confidence}"

        live_call_failed = use_live and report.get("used_fallback_ranking")
        decision_ok = report["decision"] == case.expected_decision
        assigned_ok = report.get("assigned_so_id") == case.expected_assigned_so_id
        passed = shortlist_ok and decision_ok and assigned_ok and not live_call_failed

        results.append(
            {
                "case": case.name,
                "event_id": case.event_id,
                "description": case.description,
                "mode": mode,
                "shortlist_ok": shortlist_ok,
                "actual_shortlist_order": actual_order,
                "expected_shortlist_order": case.expected_shortlist_order,
                "decision_ok": decision_ok,
                "actual_decision": report["decision"],
                "expected_decision": case.expected_decision,
                "assigned_ok": assigned_ok,
                "actual_assigned_so_id": report.get("assigned_so_id"),
                "expected_assigned_so_id": case.expected_assigned_so_id,
                "rationale": report.get("rationale"),
                "live_call_failed": live_call_failed,
                "passed": passed,
            }
        )

    return results


def print_report(results: list[dict], live: bool) -> None:
    mode_label = "LIVE OpenAI" if live else "mocked/deterministic"
    print(f"\nTerritory Coverage Agent — eval results ({mode_label} mode)")
    print("=" * 76)
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"[{status}] {r['case']:<28} ({r['event_id']}) — {r['mode']}")
        if not r["passed"]:
            if r.get("live_call_failed"):
                print("         live OpenAI call did not succeed — re-run with a working OPENAI_API_KEY")
            if not r["shortlist_ok"]:
                print(f"         shortlist order: expected {r['expected_shortlist_order']}, got {r['actual_shortlist_order']}")
            if not r["decision_ok"]:
                print(f"         decision: expected {r['expected_decision']!r}, got {r['actual_decision']!r}")
            if not r["assigned_ok"]:
                print(f"         assigned_so_id: expected {r['expected_assigned_so_id']!r}, got {r['actual_assigned_so_id']!r}")
    passed_count = sum(1 for r in results if r["passed"])
    print("=" * 76)
    print(f"{passed_count}/{len(results)} passed ({100 * passed_count / len(results):.0f}%)\n")


HISTORY_PATH = Path(__file__).resolve().parent / "history.jsonl"


def _append_history(results: list[dict], live: bool) -> None:
    """One line per run — a trend line across prompt/graph changes, not just
    a single pass rate that vanishes when the terminal scrolls."""
    passed = sum(1 for r in results if r["passed"])
    entry = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "live" if live else "mocked",
        "passed": passed,
        "total": len(results),
        "pass_rate": round(passed / len(results), 3) if results else None,
        "failed_cases": [r["case"] for r in results if not r["passed"]],
    }
    with open(HISTORY_PATH, "a") as f:
        f.write(json.dumps(entry) + "\n")


def main() -> int:
    live = "--live" in sys.argv
    json_out = None
    if "--json" in sys.argv:
        json_out = sys.argv[sys.argv.index("--json") + 1]

    results = run_evals(live=live)
    print_report(results, live)
    _append_history(results, live)

    if json_out:
        with open(json_out, "w") as f:
            json.dump(
                {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "mode": "live" if live else "mocked",
                    "results": results,
                },
                f,
                indent=2,
            )
        print(f"Wrote {json_out}")

    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
