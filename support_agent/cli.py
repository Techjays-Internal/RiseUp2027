"""Command line: uv run python -m support_agent <command>

  seed               rebuild the synthetic store database
  health             check SubAPI / LLM endpoint and the database
  ask "message"      one customer message to the LangGraph agent (headless)
  chat               interactive multi-turn conversation with the LangGraph agent
  raw "message"      one message through the hand-written raw loop (2 tools)
  serve              HTTP API for the web UI on http://127.0.0.1:8765 (docs at /docs)
"""

from __future__ import annotations

import argparse
import os
import sys

from .config import get_settings
from .observability.tracing import Tracer
from .store.seed import ensure_db, seed


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass


def _tracer(settings, mode: str, model: str | None) -> Tracer:
    return Tracer(settings.trace_dir, mode=mode, model=model or settings.agent_model,
                  price_in=settings.price_input_per_mtok, price_out=settings.price_output_per_mtok)


def _print_summary(tracer: Tracer) -> None:
    s = tracer.summary()
    rel = tracer.path.relative_to(tracer.path.parent.parent)
    print(f"\n  trace: {rel} | {s['model_calls']} model calls | {s['tool_calls']} tool calls | "
          f"{s['total_tokens']:,} tokens | {s['wall_ms'] / 1000:.1f}s | ~${s['est_cost_usd']:.4f} API-equivalent")


def _require_llm(settings) -> bool:
    from .agents.llm import gateway_health
    ok, msg = gateway_health(settings)
    if not ok:
        print(f"LLM endpoint problem: {msg}", file=sys.stderr)
    return ok


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    p = argparse.ArgumentParser(prog="python -m support_agent", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("seed", help="rebuild the synthetic store database")
    sub.add_parser("health", help="check the LLM endpoint and database")
    for name in ("ask", "raw"):
        sp = sub.add_parser(name, help=f"one message via the {'LangGraph agent' if name == 'ask' else 'raw loop'}")
        sp.add_argument("message")
        sp.add_argument("--model", default=None, help="override AGENT_MODEL")
    sp = sub.add_parser("chat", help="interactive conversation with the LangGraph agent")
    sp.add_argument("--model", default=None, help="override AGENT_MODEL")
    sp = sub.add_parser("serve", help="HTTP API for the web UI")
    sp.add_argument("--port", type=int, default=int(os.getenv("API_PORT", "8765")))
    args = p.parse_args(argv)
    settings = get_settings()

    if args.command == "seed":
        seed(settings.db_path, settings.store_today)
        print(f"Seeded {settings.db_path} (store date {settings.store_today}).")
        return 0

    ensure_db(settings.db_path, settings.store_today)

    if args.command == "health":
        from .agents.llm import gateway_health
        ok, msg = gateway_health(settings)
        print(f"LLM endpoint : {'OK  ' if ok else 'FAIL'} {msg}")
        print(f"Model        : {settings.agent_model}")
        print(f"Database     : OK   {settings.db_path} (store date {settings.store_today})")
        return 0 if ok else 1

    if args.command == "serve":
        import uvicorn  # run in-process: the uvicorn.exe launcher can be blocked on Windows
        _require_llm(settings)  # warn, but still start so /api/health can report the problem
        uvicorn.run("support_agent.api.app:create_app", factory=True, host="127.0.0.1", port=args.port)
        return 0

    if not _require_llm(settings):
        return 1

    if args.command == "raw":
        from .agents.raw_loop import run_raw_loop
        tracer = _tracer(settings, "raw_loop", args.model)
        print(run_raw_loop(settings, args.message, tracer, model=args.model))
        _print_summary(tracer)
        return 0

    from .agents.langgraph_agent import SupportAgent
    tracer = _tracer(settings, f"langgraph_{args.command}", args.model)
    agent = SupportAgent(settings, tracer, model=args.model)

    if args.command == "ask":
        print(agent.reply(args.message))
        tracer.end()
        _print_summary(tracer)
        return 0

    print("Cartwheel order resolution agent. Type 'quit' to exit.\n")
    try:
        while True:
            try:
                msg = input("you   > ").strip()
            except EOFError:
                break
            if msg.lower() in {"quit", "exit", "q"}:
                break
            if msg:
                print(f"agent > {agent.reply(msg)}\n")
    finally:
        tracer.end()
        _print_summary(tracer)
    return 0
