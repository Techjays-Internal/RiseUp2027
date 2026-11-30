"""Offers booklet agent: location -> nearby stores -> their offers -> highlighted PDF booklet."""

import argparse
import sys

from .config import OUTPUT_DIR
from .tools import RunState
from .tracing import Tracer, new_run_id


def run_agent(user_input: str, kind: str = "framework") -> dict:
    """Run one request end to end and return what happened (used by the CLI and the evals)."""
    run_id = new_run_id()
    tracer = Tracer(run_id, kind, user_input)
    state = RunState(tracer=tracer, output_dir=OUTPUT_DIR / run_id)
    status, answer = "ok", ""
    try:
        if kind == "raw":
            from .raw_loop import run_raw
            answer = run_raw(user_input, state)
        else:
            from .agent import run_framework
            answer = run_framework(user_input, state)
        if answer.startswith("Stopped:"):
            status = "step_limit"
    except Exception as exc:  # the trace must record failures too
        status, answer = "error", f"{type(exc).__name__}: {exc}"
    booklet = state.booklet
    totals = tracer.finish(status, answer=answer, booklet_pdf=booklet and booklet["pdf_path"],
                           offer_skus=[o["sku"] for o in booklet["offers"]] if booklet else [])
    return {"run_id": run_id, "status": status, "answer": answer, "booklet": booklet,
            "totals": totals, "trace_path": str(tracer.path), "events": tracer.events}


def print_trace(events: list[dict]) -> None:
    for e in events:
        if e["event"] == "model_call":
            calls = f"ERROR: {e['error']}" if e.get("error") else (
                ", ".join(c["name"] for c in e["tool_calls"]) or "final answer")
            print(f"  [{e['step']:>2}] model  {e['latency_ms']:>6} ms  in={e['prompt_tokens']} "
                  f"out={e['completion_tokens']}  -> {calls}")
        elif e["event"] == "tool_call":
            status = f"ERROR: {e['error']}" if e["error"] else "ok"
            print(f"       tool   {e['latency_ms']:>6} ms  {e['tool']}({e['args']}) {status}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an offers booklet for a location.")
    parser.add_argument("request", help='e.g. "Offers near Kakkanad, Kochi"')
    parser.add_argument("--agent", choices=["framework", "raw"], default="framework",
                        help="framework = Pydantic AI agent (default); raw = hand-written loop")
    args = parser.parse_args()

    from .config import check_llm_endpoint
    check_llm_endpoint()
    result = run_agent(args.request, args.agent)

    print("\nTrace:")
    print_trace(result["events"])
    t = result["totals"]
    print(f"\nTotals: {t['model_calls']} model calls, {t['tool_calls']} tool calls, "
          f"{t['prompt_tokens']} in / {t['completion_tokens']} out tokens, {t['latency_ms'] / 1000:.1f} s")
    print(f"Trace file: {result['trace_path']}")
    if result["booklet"]:
        print(f"Booklet: {result['booklet']['pdf_path']} ({len(result['booklet']['offers'])} offers)")
    else:
        print("Booklet: not created")
    print(f"\nAgent: {result['answer']}")
    sys.exit(0 if result["status"] == "ok" else 1)
