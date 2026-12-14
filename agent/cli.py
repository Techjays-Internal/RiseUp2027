"""sherlog investigate --logs <parquet> --from <iso> --to <iso>"""
from __future__ import annotations

import argparse
import pathlib
import sys

from dotenv import load_dotenv

from agent.actions import DEFAULT_PATH as ACTIONS_PATH, ActionError, PendingActions, review
from agent.engine import investigate, write_report
from agent.loop import MAX_STEPS
from agent.memory import DEFAULT_PATH, CampaignMemory
from agent.policy import Policy
from agent.schemas import Period
from agent.store import LogStore, parse_time
from agent.webui.runs import DEFAULT_RUNS_DIR as RUNS_DIR

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _who() -> str:
    import getpass
    try:
        return getpass.getuser()
    except Exception:
        return "unknown"


def _actions_cmd(args) -> int:
    pa = PendingActions(args.actions_file)
    if args.verb == "list":
        recs = pa.list(args.status)
        for r in recs:
            print(f"{r['id']}  {r['status']:11s} {r['type']} {r['target']} {r['ttl_hours']}h conf={r['confidence']:.2f}  "
                  f"{r['period']['start'][:16]}..{r['period']['end'][11:16]}  {r['rationale'][:60]}")
        if not recs:
            print("no actions")
        return 0
    try:
        rec = pa.approve(args.id, by=_who(), policy=Policy.load()) if args.verb == "approve" else pa.deny(args.id, by=_who())
    except ActionError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"{rec['id']} {rec['status']} by {rec['decided_by']}" + ("  (recorded only: Sherlog does not change any firewall)" if rec["status"] == "approved" else ""))
    return 0


def main(argv: list[str] | None = None) -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser(prog="sherlog")
    sub = ap.add_subparsers(dest="cmd", required=True)
    inv = sub.add_parser("investigate", help="investigate one time period of HTTP logs")
    inv.add_argument("--logs", required=True, help="parquet file of requests (e.g. evals/cases/dev/<id>/window.parquet)")
    inv.add_argument("--from", dest="start", required=True, help="ISO-8601 start (UTC)")
    inv.add_argument("--to", dest="end", required=True, help="ISO-8601 end (UTC)")
    inv.add_argument("--model", help="provider/model (default: $SHERLOG_MODEL); 'fake' = scripted stand-in, no API key needed")
    inv.add_argument("--max-steps", type=int, default=MAX_STEPS)
    inv.add_argument("--engine", default="pydantic_ai", choices=["pydantic_ai", "raw"])
    inv.add_argument("--out", default=str(ROOT / "reports"))
    inv.add_argument("--memory", default=str(DEFAULT_PATH), help="campaign memory file (default: state/campaigns.json)")
    inv.add_argument("--no-memory", action="store_true", help="do not read or write campaign memory")
    inv.add_argument("--max-cost", type=float, default=None, help="stop the run at this spend in USD (default $0.50)")
    inv.add_argument("--approve", action="store_true",
                     help="ask y/N for each proposed action on this terminal (never auto-approves; without a terminal they stay pending)")
    inv.add_argument("--actions-file", default=str(ACTIONS_PATH), help="pending actions file (default: state/pending_actions.json)")
    ac = sub.add_parser("actions", help="review actions Sherlog proposed (nothing is executed)")
    ac.add_argument("--actions-file", default=str(ACTIONS_PATH))
    acs = ac.add_subparsers(dest="verb", required=True)
    lst = acs.add_parser("list", help="show proposed actions")
    lst.add_argument("--status", choices=["pending", "approved", "denied", "auto_denied"])
    for verb in ("approve", "deny"):
        acs.add_parser(verb, help=f"{verb} one proposed action").add_argument("id")
    ui = sub.add_parser("ui", help="local web UI: connect a log file and ask questions in plain English")
    ui.add_argument("--logs", help="path to a .parquet/.csv log file or folder to connect at start-up")
    ui.add_argument("--port", type=int, default=8765)
    ui.add_argument("--no-open", action="store_true", help="do not open the browser")
    ui.add_argument("--engine", default="pydantic_ai", choices=["pydantic_ai", "raw"])
    args = ap.parse_args(argv)
    if args.cmd == "actions":
        return _actions_cmd(args)
    if args.cmd == "ui":
        from agent.webui.server import serve
        return serve(port=args.port, logs=args.logs, open_browser=not args.no_open, engine=args.engine,
                     memory=CampaignMemory(DEFAULT_PATH), actions=PendingActions(ACTIONS_PATH),
                     runs_dir=RUNS_DIR)

    try:
        period = Period(start=parse_time(args.start), end=parse_time(args.end))
    except ValueError:
        print("error: --from/--to must be ISO-8601, e.g. 2020-07-18T10:00:00Z", file=sys.stderr)
        return 2
    if period.start >= period.end:
        print("error: --from must be before --to", file=sys.stderr)
        return 2
    logs = pathlib.Path(args.logs)
    if not logs.exists():
        print(f"error: logs file not found: {logs}", file=sys.stderr)
        return 2

    model, complete = args.model, None
    if model == "fake":  # scripted stand-in for a model: shows the full flow with no API key (not a quality result)
        from evals.fake_model import ScriptedModel, pai_function_model
        model, complete = (pai_function_model(), None) if args.engine == "pydantic_ai" else ("fake", ScriptedModel())
    policy, pending = Policy.load(), PendingActions(args.actions_file)
    report, run, trace = investigate(period, LogStore.from_parquet(logs), model=model, max_steps=args.max_steps,
                                      engine=args.engine, complete=complete,
                                      memory=None if args.no_memory else CampaignMemory(args.memory),
                                      max_cost=args.max_cost, policy=policy, actions=pending)
    md, js = write_report(report, run, pathlib.Path(args.out))
    print(f"verdict: {report.verdict.value}{' (incomplete)' if report.incomplete else ''}")
    cost = f"${run.cost_usd:.4f}" if run.cost_usd else "n/a"
    print(f"cost:    {cost} ({run.input_tokens + run.output_tokens:,} tokens, {run.steps} model steps, "
          f"{run.latency_ms / 1000:.1f}s model time)")
    if run.report is None:
        errs = [e["error"] for e in trace.events if e["type"] == "error"]
        print(f"error:   {errs[-1] if errs else run.stop_reason}", file=sys.stderr)
    for rc in report.recurring:
        print(f"seen before: campaign {rc.campaign_index + 1} is {rc.memory_id}, first seen {rc.first_seen_overall:%Y-%m-%d %H:%M}, "
              f"{rc.windows_seen_before} earlier window(s)")
    for r in report.rejected_actions:
        print(f"refused: {r.action.type.value} {r.action.target}: {r.reason}")
    if report.pending_action_ids:
        print(f"proposed actions (not applied): {', '.join(report.pending_action_ids)}")
        if args.approve:
            ask = (lambda rec: input(f"  approve {rec['type']} {rec['target']} for {rec['ttl_hours']}h "
                                     f"(confidence {rec['confidence']:.2f})? [y/N] ").strip().lower() == "y") if sys.stdin.isatty() else None
            if ask is None:
                print("  no terminal to ask on: left pending. Use `sherlog actions approve <id>`.")
            review(pending, report.pending_action_ids, policy, ask=ask, by=_who())
    print(f"report:  {md}\n         {js}\ntrace:   {trace.path}")
    return 0 if run.report is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())
