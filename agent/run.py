"""Link one email to a load, from the command line.

    python -m agent.run examples/link_email.json            # asks before it writes
    python -m agent.run examples/link_email.json --dry-run  # never writes

Prints the step-by-step trace (model calls, tool calls, results, tokens, latency, cost) and saves it as JSON
under traces/ (masked text only). A proposed link is written to state/links.json only after you type y.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from .config import ROOT, load_env

load_env()

from pipeline.llm import LocalLLM  # noqa: E402  (after .env, so LOCAL_LLM_URL applies)

from . import harness as H  # noqa: E402
from .tools import FaultyStore, LoadStore  # noqa: E402


def print_trace(r: H.Result) -> None:
    for s in r.steps:
        if s.kind == "model":
            print(f"  {s.n:>2} model  -> {s.result:<44} {s.prompt_tokens:>5} in {s.completion_tokens:>3} out "
                  f"{s.ms / 1000:5.1f} s  ${s.cost_api_usd:.6f}")
        elif s.kind == "tool":
            a = json.dumps(s.args)[:70]
            print(f"  {s.n:>2} tool   {s.name}({a})" + (f"  x{s.attempts}" if s.attempts > 1 else ""))
            print(f"           <- {s.result[:110]}")
        else:
            print(f"  {s.n:>2} GUARD  {s.guard}: {s.result[:100]}")
    print(f"\nstatus: {r.status}  load: {r.load_id or '-'}  ({r.reason})")
    print(f"{r.model_calls} model calls, {r.tool_calls} tool calls, {r.prompt_tokens + r.completion_tokens} tokens, "
          f"{r.ms / 1000:.1f} s; cost $0 local (${r.cost_api_usd:.5f} at the old API price)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("email", nargs="?", default=os.path.join(ROOT, "examples", "link_email.json"))
    ap.add_argument("--dry-run", action="store_true", help="never write, even if you would say yes")
    ap.add_argument("--yes", action="store_true", help="confirm a proposed link without asking")
    ap.add_argument("--fault", choices=["down", "slow", "malformed", "empty", "flaky"], help="break the load service")
    a = ap.parse_args()

    email = json.load(open(a.email, encoding="utf-8"))
    links = os.path.join(ROOT, "state", "links.json")
    store = FaultyStore(a.fault, links_path=links) if a.fault else LoadStore(links_path=links)
    llm = LocalLLM()
    print(f"model: {llm.model_name()} (local)\n")
    r = H.run(email, llm, store, trace_dir=os.path.join(ROOT, "traces"))
    print_trace(r)
    if r.status == "proposed" and not a.dry_run:
        def ask(res):
            if a.yes:
                return True
            if not sys.stdin.isatty():
                print("not confirmed (no terminal to ask); nothing written")
                return False
            return input(f"\nLink this email to {res.load_id}? [y/N] ").strip().lower() == "y"
        rec = H.confirm_and_link(r, store, ask)
        print(f"linked and saved to state/links.json: {rec}" if rec else "nothing written")


if __name__ == "__main__":
    main()
