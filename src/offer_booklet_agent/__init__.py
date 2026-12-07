"""Offers booklet agent: location -> nearby stores -> their offers -> highlighted PDF booklet."""

import argparse
import sys

from .config import OUTPUT_DIR
from .tools import Confirm, RunState, RunStopped
from .tracing import Tracer, new_run_id


def run_agent(user_input: str, kind: str = "framework", confirm: Confirm | None = None,
              max_cost_usd: float | None = None) -> dict:
    """Run one request end to end and return what happened (used by the CLI and the evals).
    confirm is asked before the booklet is written; without it, the write is refused.
    max_cost_usd overrides the per-run cost cap (AGENT_MAX_COST_USD)."""
    run_id = new_run_id()
    tracer = Tracer(run_id, kind, user_input)
    state = RunState(tracer=tracer, output_dir=OUTPUT_DIR / run_id, confirm=confirm)
    if max_cost_usd is not None:
        state.max_cost_usd = max_cost_usd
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
    except RunStopped as exc:  # a harness guard (loop, budget) ended the run cleanly
        status, answer = exc.status, f"Stopped: {exc}"
    except Exception as exc:  # the trace must record failures too
        status, answer = "error", f"{type(exc).__name__}: {exc}"
    booklet = state.booklet
    totals = tracer.finish(status, answer=answer, booklet_pdf=booklet and booklet["pdf_path"],
                           offer_skus=[o["sku"] for o in booklet["offers"]] if booklet else [])
    return {"run_id": run_id, "status": status, "answer": answer, "booklet": booklet,
            "totals": totals, "trace_path": str(tracer.path), "events": tracer.events}


def fmt_cost(usd: float | None) -> str:
    return "$?" if usd is None else f"${usd:.4f}"


def print_trace(events: list[dict]) -> None:
    for e in events:
        if e["event"] == "model_call":
            calls = f"ERROR: {e['error']}" if e.get("error") else (
                ", ".join(c["name"] for c in e["tool_calls"]) or "final answer")
            print(f"  [{e['step']:>2}] model  {e['latency_ms']:>6} ms  in={e['prompt_tokens']} "
                  f"out={e['completion_tokens']}  {fmt_cost(e.get('cost_usd'))}  -> {calls}")
        elif e["event"] == "tool_call":
            status = f"ERROR: {e['error']}" if e["error"] else "ok"
            print(f"       tool   {e['latency_ms']:>6} ms  {e['tool']}({e['args']}) {status}")


def ask_before_writing(title: str, offers: list[dict]) -> bool:
    """Week 2 guard: the booklet is the agent's only write, so the shopper approves it first."""
    print(f"\nThe agent wants to create '{title}' with {len(offers)} offers:")
    for o in offers:
        deal = o["offer_label"] or (f"₹{o['previous_price']:,.0f} → ₹{o['current_price']:,.0f}"
                                    if o["previous_price"] else f"₹{o['current_price']:,.0f}")
        print(f"  - {o['store_name']}: {o['name']} ({deal})")
    try:
        return input("Create the booklet? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an offers booklet for a location.")
    parser.add_argument("request", help='e.g. "Offers near Kakkanad, Kochi"')
    parser.add_argument("--agent", choices=["framework", "raw"], default="framework",
                        help="framework = Pydantic AI agent (default); raw = hand-written loop")
    parser.add_argument("--yes", action="store_true", help="write the booklet without asking")
    args = parser.parse_args()

    from .config import check_llm_endpoint
    check_llm_endpoint()
    confirm = (lambda title, offers: True) if args.yes else ask_before_writing if sys.stdin.isatty() else None
    result = run_agent(args.request, args.agent, confirm)

    print("\nTrace:")
    print_trace(result["events"])
    t = result["totals"]
    print(f"\nTotals: {t['model_calls']} model calls, {t['tool_calls']} tool calls, "
          f"{t['prompt_tokens']} in / {t['completion_tokens']} out tokens, {t['latency_ms'] / 1000:.1f} s, "
          f"{fmt_cost(t['cost_usd'])} at API list price")
    print(f"Trace file: {result['trace_path']}")
    if result["booklet"]:
        print(f"Booklet: {result['booklet']['pdf_path']} ({len(result['booklet']['offers'])} offers)")
    else:
        print("Booklet: not created")
    print(f"\nAgent: {result['answer']}")
    sys.exit(0 if result["status"] == "ok" else 1)
