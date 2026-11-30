"""Run the Coverage Agent on one input, from the command line — no server needed.

Examples (see README "Problem" section):
    python -m app.coverage.cli EVT-0001                            # the seeded demo event
    python -m app.coverage.cli --absent SO-011 --territory TR-NO1  # synth: North territory
    python -m app.coverage.cli --absent SO-001 --territory TR-SO1  # synth: ambiguous (cross-region strong vs same-region)

Prints the decision, the grounded rationale, and the inline step trace (tool
calls + tokens + latency). Runs live against Gemini when GEMINI/GOOGLE creds are
set; otherwise the agent's deterministic fallback still produces a report.
"""

import argparse
import json

from .db import get_connection
from .graph import run_coverage_agent


def _synth_event(conn, absent_so: str, territory_id: str) -> str:
    event_id = f"CLI-{absent_so}-{territory_id}"
    conn.execute(
        "INSERT OR REPLACE INTO absence_events "
        "(event_id, so_id, territory_id, start_date, end_date, reason, status) "
        "VALUES (?, ?, ?, '2026-12-07', NULL, 'cli_adhoc', 'open')",
        (event_id, absent_so, territory_id),
    )
    conn.commit()
    return event_id


def main() -> None:
    p = argparse.ArgumentParser(description="Run the Territory Coverage Agent on one input.")
    p.add_argument("event_id", nargs="?", default="EVT-0001", help="an existing absence event id")
    p.add_argument("--absent", help="synthesize an event: the absent SO id (needs --territory)")
    p.add_argument("--territory", help="synthesize an event: the territory id to cover")
    p.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = p.parse_args()

    conn = get_connection()
    if args.absent and args.territory:
        event_id = _synth_event(conn, args.absent, args.territory)
    else:
        event_id = args.event_id

    report = run_coverage_agent(conn, event_id)

    if args.json:
        print(json.dumps(report, indent=2))
        return

    print(f"\n=== Coverage decision for {event_id} ===")
    print(f"decision   : {report['decision'].upper()}")
    print(f"assigned   : {report['assigned_so_id']}")
    print(f"confidence : {report['confidence']}")
    print(f"fallback   : {report['used_fallback_ranking']}  (True = LLM unavailable/invalid)")
    print(f"rationale  : {report['rationale']}")
    if report.get("hold_reason"):
        print(f"hold_reason: {report['hold_reason']}")
    ts = report.get("trace_summary", {})
    print(
        f"\ntrace: {ts.get('llm_calls', 0)} LLM call(s), {ts.get('tool_calls', 0)} tool call(s) "
        f"{ts.get('tools_used', [])}; {ts.get('total_tokens_in', 0)}→{ts.get('total_tokens_out', 0)} tokens, "
        f"{ts.get('total_latency_ms', 0)}ms"
    )
    for t in report.get("trace", []):
        if t["type"] == "tool":
            print(f"  · tool {t['name']}({json.dumps(t.get('args', {}))}) → {t['summary']} [{t['latency_ms']}ms]")
        else:
            print(f"  · llm  step{t['step']}: {t['summary']} [{t.get('tokens_in')}→{t.get('tokens_out')} tok, {t['latency_ms']}ms]")


if __name__ == "__main__":
    main()
