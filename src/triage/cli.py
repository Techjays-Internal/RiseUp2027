"""uv run triage eval | show <mail-id> | review <mail-id> | graph   [--backend api|subapi]"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import anthropic
import openai
from langgraph.types import Command

from triage.agent import DEFAULT_EFFORT, DEFAULT_MODEL, TriageAgent, render_mail
from triage.evaluate import (
    format_comparison,
    format_report,
    load_gold,
    run_eval,
    write_results,
)
from triage.graph import TriagePipeline, apply_decision, build_graph
from triage.scoring import score_case
from triage.subapi import DEFAULT_BASE_URL, SubApiAgent, make_client

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GOLD = ROOT / "data" / "gold" / "week1.jsonl"
RESULTS = ROOT / "results"
REVIEWS = RESULTS / "reviews.jsonl"


def main(argv: list[str] | None = None) -> int:
    # A Windows console (cp1252) cannot print every character a model may write; replace, don't crash.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="triage")
    sub = parser.add_subparsers(dest="command", required=True)

    ev = sub.add_parser("eval", help="run the graph over the gold set and score it")
    ev.add_argument("--model", action="append", help="repeat to compare models")
    ev.add_argument("--only", action="append", help="mail id(s) to run")

    show = sub.add_parser("show", help="triage one gold mail, print the record and its scores")
    review = sub.add_parser("review", help="triage one gold mail, then pause for a person")
    for p in (show, review):
        p.add_argument("mail_id")
        p.add_argument("--model", default=DEFAULT_MODEL)

    sub.add_parser("graph", help="print the graph as a Mermaid diagram")

    ui = sub.add_parser("ui", help="open the local triage console (Flow + Accuracy) in a browser")
    ui.add_argument("--model", default=DEFAULT_MODEL)
    ui.add_argument("--port", type=int, default=8765)

    for p in (ev, show, review, ui):
        p.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
        p.add_argument("--effort", default=DEFAULT_EFFORT)
        p.add_argument("--prompt", default="v1")
        p.add_argument("--backend", choices=("auto", "api", "subapi"),
                       default=os.environ.get("TRIAGE_BACKEND", "auto"),
                       help="auto (default): the API if a key is set, otherwise SubAPI. "
                            "api: Anthropic API key. subapi: local SubAPI gateway on a Claude "
                            "subscription (dev only)")
        p.add_argument("--subapi-url", default=os.environ.get("SUBAPI_BASE_URL", DEFAULT_BASE_URL))

    args = parser.parse_args(argv)

    if args.command == "graph":
        graph = build_graph(TriageAgent(client=None), review=True)
        print(graph.get_graph().draw_mermaid())
        return 0

    if args.backend == "auto":
        has_key = any(getattr(anthropic.Anthropic(), a, None)
                      for a in ("api_key", "auth_token", "credentials"))
        args.backend = "api" if has_key else "subapi"
        print(f"backend: {args.backend} ({'API key found' if has_key else 'no API key, using SubAPI'})",
              file=sys.stderr)

    if args.backend == "subapi":
        sub_client = make_client(args.subapi_url, os.environ.get("SUBAPI_API_KEY", "local-dev"))
        make_agent = lambda model: SubApiAgent(sub_client, model, args.effort, args.prompt)
    else:
        client = anthropic.Anthropic()
        if not any(getattr(client, a, None) for a in ("api_key", "auth_token", "credentials")):
            print("No Claude API credentials found. Set ANTHROPIC_API_KEY first (Rise Up: keys "
                  "come through Vinayak), or use --backend subapi with a running SubAPI gateway."
                  "\n  bash:        export ANTHROPIC_API_KEY=sk-ant-...\n"
                  "  PowerShell:  $env:ANTHROPIC_API_KEY = 'sk-ant-...'", file=sys.stderr)
            return 2
        make_agent = lambda model: TriageAgent(client, model, args.effort, args.prompt)

    try:
        return run_command(args, load_gold(args.gold), make_agent)
    except openai.APIConnectionError:
        print(f"SubAPI is not answering at {args.subapi_url}. Start the gateway first "
              "(in the subAPI folder: npm start), or pass --subapi-url.", file=sys.stderr)
        return 2


def run_command(args, cases, make_agent) -> int:
    if args.command == "ui":
        import uvicorn

        from triage.web import create_app

        settings = {"model": args.model, "effort": args.effort, "prompt": args.prompt,
                    "backend": args.backend}
        app = create_app(make_agent, cases, RESULTS, REVIEWS, settings)
        print(f"Triage console: http://127.0.0.1:{args.port}   ({args.model} via {args.backend};"
              " Ctrl+C to stop)")
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
        return 0

    if args.command in ("show", "review"):
        case = next((c for c in cases if c.mail.id == args.mail_id), None)
        if case is None:
            print(f"no mail {args.mail_id} in {args.gold}", file=sys.stderr)
            return 2
        agent = make_agent(args.model)
        print(render_mail(case.mail), "\n")
        if args.command == "review":
            return review_one(agent, case)
        run = TriagePipeline(agent).triage(case.mail)
        print(run.result.model_dump_json(indent=2) if run.result else f"no record: {run.error}")
        print_flags(run.flags)
        print("\nscores:", score_case(case, run.result))
        print(f"{run.served_by} via {run.backend}  {run.latency_s:.1f}s  in {run.input_tokens}"
              f" out {run.output_tokens}  ${run.cost_usd or 0:.4f}")
        return 0

    if args.only:
        cases = [c for c in cases if c.mail.id in set(args.only)]
    reports = []
    for model in args.model or [DEFAULT_MODEL]:
        print(f"\n{model} via {args.backend}: {len(cases)} mails")
        pipeline = TriagePipeline(make_agent(model))
        report = run_eval(pipeline, cases)
        print(format_report(report))
        print(f"results: {write_results(report, RESULTS)} (+ .md)")
        reports.append(report)
    if len(reports) > 1:
        print(format_comparison(reports))
    return 0


def review_one(agent, case, ask=input, say=print, log: Path = REVIEWS) -> int:
    """Run the graph until it pauses at the review step, ask the person, then resume it."""
    graph = build_graph(agent, review=True)
    config = {"configurable": {"thread_id": f"{case.mail.id}-{datetime.now():%H%M%S%f}"}}
    paused = graph.invoke({"mail": case.mail}, config)
    payload = paused["__interrupt__"][0].value
    run = graph.get_state(config).values["run"]

    say(json.dumps(payload["record"], indent=2) if payload["record"]
        else f"no record: {payload['error']}")
    print_flags(payload["flags"], say)
    while True:
        answer = ask_decision(ask, say)
        try:
            apply_decision(run.result, answer)  # check it here, so a typo is a retry, not a crash
            break
        except ValueError as exc:
            say(f"not applied: {exc}")

    decision = graph.invoke(Command(resume=answer), config)["decision"]
    say(f"\n{decision['action']}ed" if decision["action"] != "edit" else "\nedited")
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "at": datetime.now().isoformat(timespec="seconds"),
            "mail_id": case.mail.id,
            "model": run.model,
            "served_by": run.served_by,
            "backend": run.backend,
            "prompt_version": agent.prompt_version,
            "agent_record": run.result.model_dump() if run.result else None,
            "flags": payload["flags"],
            "decision": decision,
        }) + "\n")
    say(f"saved to {log}")
    return 0


def ask_decision(ask=input, say=print) -> dict:
    while True:
        choice = ask("\n[a]ccept, [e]dit or [r]eject? ").strip().lower()[:1]
        if choice == "a":
            return {"action": "accept"}
        if choice == "r":
            return {"action": "reject", "note": ask("why? ").strip()}
        if choice == "e":
            say('one change per line as field=value, blank line to finish. Plain text for text '
                'fields, null to empty one, JSON for items.  e.g.  urgency=high   po_number=null')
            changes = {}
            while line := ask("  > ").strip():
                key, _, raw = line.partition("=")
                changes[key.strip()] = parse_value(raw)
            return {"action": "edit", "changes": changes, "note": ask("why? ").strip()}


def parse_value(raw: str):
    """null -> None, [..] / {..} -> JSON, anything else stays text (so a PO like 12345 stays a
    string). Bad JSON is kept as text and fails validation with a readable message."""
    raw = raw.strip()
    if raw == "null":
        return None
    if raw[:1] in ("[", "{"):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
    return raw


def print_flags(flags: list[str], say=print) -> None:
    if flags:
        say("\nflagged for the reviewer:")
        for flag in flags:
            say(f"  - {flag}")


if __name__ == "__main__":
    raise SystemExit(main())
