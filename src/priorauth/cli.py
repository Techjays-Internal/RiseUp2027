"""Headless CLI.

    uv run priorauth run case_001                 # run to the clinician pause, print the packet
    uv run priorauth run case_001 --review sign_off --note "OK to send"
    uv run priorauth cases                        # list cases
"""
from __future__ import annotations

import argparse
import json
import sys

from . import data
from .config import get_settings
from .graph import build_graph
from .runner import resume_run, start_run

COLORS = {"ready_to_submit": "\033[32m", "needs_more_info": "\033[33m",
          "route_to_clinician": "\033[35m", "no_auth_required": "\033[36m"}


def _print_packet(p: dict) -> None:
    c = COLORS.get(p["status"], "")
    print(f"\n{c}■ {p['status']}\033[0m  — {p['status_reason']}")
    print(f"  {p['order']['description']} (CPT {p['order']['cpt']}) · {p['insurer_name']}")
    for cr in p["criteria"]:
        cites = ", ".join(e["id"] for e in cr["evidence"]) or "—"
        print(f"  {cr['id']} {cr['status']:<22} {cr['title']}  [{cites}]")
        print(f"     {cr['rationale']}")
    for m in p["missing_items"]:
        print(f"  missing: {m['code']} — {m['label']}")
    if p.get("summary"):
        print(f"\n  {p['summary']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="priorauth")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run one case to the clinician pause")
    r.add_argument("case_id")
    r.add_argument("--review", choices=["sign_off", "return_for_info", "decline_to_submit"],
                   help="resume immediately with this clinician decision")
    r.add_argument("--note", default="")
    r.add_argument("--json", action="store_true", help="print the packet as JSON")
    sub.add_parser("cases", help="list cases")
    args = ap.parse_args(argv)

    if args.cmd == "cases":
        for cid in data.list_case_ids():
            b, e = data.load_bundle(cid), data.load_expected(cid) or {}
            print(f"{cid}  {b['coverage']['insurer']:<10} {e.get('expected_status', '?'):<20} {b['title']}")
        return 0

    if not get_settings().configured:
        print("Model not configured: copy .env.example to .env and set OPENAI_API_KEY, OPENAI_BASE_URL, MODEL_NAME.")
        return 2
    graph = build_graph()
    out = start_run(graph, args.case_id)
    if args.json:
        print(json.dumps(out["packet"], indent=2))
    else:
        _print_packet(out["packet"])
        t = out["totals"]
        print(f"\n  paused at clinician_review: {out['paused_at_clinician_review']} · "
              f"tokens {t['tokens_in']}→{t['tokens_out']} · "
              f"{'$%.4f' % t['cost_usd'] if t.get('cost_usd') is not None else 'cost n/a'} · {t['elapsed_ms']} ms · trace traces/{out['run_id']}.jsonl")
    if args.review:
        res = resume_run(graph, out["run_id"], {"decision": args.review, "note": args.note})
        print(f"  clinician decision recorded: {res['clinician_review']['decision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
