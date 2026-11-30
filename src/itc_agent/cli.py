"""Command line: itc check | run | eval | gen | graph | serve"""

from __future__ import annotations

import argparse
import sys
import time

from rich.console import Console

from .config import CASES_DIR, Settings
from .domain import inr

console = Console(highlight=False)


def cmd_check(_: argparse.Namespace) -> int:
    from openai import OpenAI

    s = Settings()
    console.print(f"LLM_BASE_URL={s.base_url}  AGENT_MODEL={s.model}")
    try:
        t0 = time.perf_counter()
        r = OpenAI(base_url=s.base_url, api_key=s.api_key, timeout=60, max_retries=0).chat.completions.create(
            model=s.model, messages=[{"role": "user", "content": "Reply with the single word: ok"}]
        )
        console.print(f"[green]✓[/green] model replied {r.choices[0].message.content!r} in {time.perf_counter() - t0:.1f}s")
        return 0
    except Exception as e:
        console.print(f"[red]✗ could not reach the model:[/red] {type(e).__name__}: {e}")
        console.print("If you use SubAPI: in the subAPI folder run `npm start` (Node 22+), then retry.")
        return 1


def cmd_run(a: argparse.Namespace) -> int:
    from .runner import run_case

    r = run_case(a.case, engine=a.engine, model=a.model, max_steps=a.max_steps, quiet=a.quiet, disable_tools=a.disable_tool)
    s = r["summary"]
    console.print()
    console.print(f"[bold]Safe to claim now {inr(s['claim_now'])}[/bold] · at risk {inr(s['at_risk'])} · next period {inr(s['claim_next_period'])} · not claimable {inr(s['not_claimable'])} · missing in books {inr(s['unrecorded_in_books'])}")
    console.print(f"Emails drafted: {len(r['emails'])} · open rows: {len(r['open_rows'])}")
    if r["final_message"]:
        console.print(f"\n[bold]Agent:[/bold] {r['final_message']}")
    console.print(f"\nReport: {r['run_dir']}/report.md\nTrace:  {r['run_dir']}/trace.jsonl")
    return 0 if r["stop_reason"] == "completed" else 1


def cmd_eval(a: argparse.Namespace) -> int:
    from .evals import run_eval

    out = run_eval(engine=a.engine, cases=a.cases.split(",") if a.cases else None, workers=a.workers, model=a.model, disable_tools=a.disable_tool)
    return 0 if out["overall"]["passed"] == out["overall"]["cases"] or not a.strict else 1


def cmd_gen(_: argparse.Namespace) -> int:
    from .synth import generate

    for ans in generate(CASES_DIR):
        console.print(f"{ans['case']}: {len(ans['rows'])} graded rows · {ans['tests']}")
    return 0


def cmd_serve(a: argparse.Namespace) -> int:
    from .server import serve

    serve(host=a.host, port=a.port)
    return 0


def cmd_graph(_: argparse.Namespace) -> int:
    from .engines.graph import mermaid

    print(mermaid())
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="itc", description="ITC Recovery Agent: GSTR-2B vs purchase register reconciliation")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="check the model endpoint in .env answers").set_defaults(fn=cmd_check)
    r = sub.add_parser("run", help="reconcile one case")
    r.add_argument("case", nargs="?", default="case_00", help="case name in data/cases or a folder path (default case_00)")
    r.add_argument("--engine", choices=["graph", "raw", "rules"], default="graph")
    r.add_argument("--model", default=None, help="override AGENT_MODEL (e.g. claude/haiku)")
    r.add_argument("--max-steps", type=int, default=None)
    r.add_argument("--quiet", action="store_true", help="no live trace on the console")
    r.add_argument("--disable-tool", action="append", default=[], metavar="NAME", help="ablation: hide a tool from the agent (repeatable)")
    r.set_defaults(fn=cmd_run)
    e = sub.add_parser("eval", help="run the golden set and grade it")
    e.add_argument("--engine", choices=["graph", "raw", "rules"], default="graph")
    e.add_argument("--cases", default=None, help="comma-separated subset, e.g. case_00,case_05")
    e.add_argument("--workers", type=int, default=2, help="parallel cases (SubAPI serves 2 at a time by default)")
    e.add_argument("--model", default=None)
    e.add_argument("--strict", action="store_true", help="exit 1 if any case fails")
    e.add_argument("--disable-tool", action="append", default=[], metavar="NAME", help="ablation: hide a tool from the agent, to check the evals catch a weakened agent")
    e.set_defaults(fn=cmd_eval)
    sub.add_parser("gen", help="regenerate the synthetic cases in data/cases").set_defaults(fn=cmd_gen)
    sub.add_parser("graph", help="print the LangGraph as Mermaid").set_defaults(fn=cmd_graph)
    sv = sub.add_parser("serve", help="start the local web UI (React) and API")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8790)
    sv.set_defaults(fn=cmd_serve)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
