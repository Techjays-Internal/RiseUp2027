"""Command line: `invoice-agent check | generate | run <invoice.pdf> | eval`."""

from __future__ import annotations

import argparse
import json
import sys

from . import config


def _print_event(event: dict) -> None:
    if event["type"] == "model_call":
        if event.get("error"):
            print(f"  [{event['step']}] model ERROR {event['error']}")
            return
        calls = ", ".join(f"{c['name']}({c['arguments']})" for c in event["tool_calls"]) or "(text)"
        print(f"  [{event['step']}] model {event['latency_ms'] / 1000:5.1f}s "
              f"in={event.get('prompt_tokens')} out={event.get('completion_tokens')} -> {calls}")
    else:
        status = f"ERROR {event['error']}" if event.get("error") else "ok"
        print(f"      tool {event['name']} {event['latency_ms']}ms {status}")


def cmd_check(args: argparse.Namespace) -> int:
    """Preflight: settings, data and model endpoint, each with the fix if it fails."""
    import openai

    from . import db

    settings = config.load_settings()
    ok = True

    def line(passed: bool, label: str, detail: str, fix: str = "") -> None:
        nonlocal ok
        ok = ok and passed
        print(f"  {'✓' if passed else '✗'} {label:<16} {detail}")
        if not passed and fix:
            print(f"      → {fix}")

    env_file = config.PROJECT_ROOT / ".env"
    line(True, ".env", "found" if env_file.exists() else "not found, using defaults (.env.example values)")
    print(f"    model={settings.model} endpoint={settings.base_url} max_steps={settings.max_steps}")

    try:
        cases = [json.loads(l) for l in (config.EVALS_DIR / "cases.jsonl").read_text().splitlines() if l.strip()]
        missing = [c["invoice"] for c in cases if not (config.PROJECT_ROOT / c["invoice"]).is_file()]
        with db.connect_ro() as conn:
            vendors = conn.execute("SELECT COUNT(*) FROM vendors").fetchone()[0]
            pos = conn.execute("SELECT COUNT(*) FROM purchase_orders").fetchone()[0]
        line(not missing, "data", f"{len(cases)} cases, {len(cases) - len(missing)} invoice PDFs, "
             f"{vendors} vendors, {pos} purchase orders",
             f"missing {missing[:3]}; rebuild with `uv run invoice-agent generate`")
    except (OSError, ValueError, KeyError) as e:
        line(False, "data", f"{type(e).__name__}: {e}", "rebuild with `uv run invoice-agent generate`")

    client = openai.OpenAI(base_url=settings.base_url, api_key=settings.api_key, timeout=8, max_retries=0)
    try:
        names = [m.id for m in client.models.list().data]
        line(True, "endpoint", f"reachable, serves {len(names)} model name(s)")
    except openai.APIError as e:
        line(False, "endpoint", f"not reachable at {settings.base_url} ({type(e).__name__})",
             "start SubAPI (`npm start` in its folder) and check "
             "`curl http://127.0.0.1:8787/health`, or point LLM_BASE_URL in .env at your endpoint")
        names = None

    if args.live and names is not None:
        try:
            resp = client.chat.completions.create(
                model=settings.model, messages=[{"role": "user", "content": "Reply with the single word: ok"}],
                timeout=settings.timeout_s)
            text = (resp.choices[0].message.content or "").strip()
            line(bool(text), "model call", f"{settings.model} replied {text[:20]!r}")
        except openai.APIError as e:
            line(False, "model call", f"{type(e).__name__}: {str(e)[:120]}",
                 "check the model name in .env (LLM_MODEL) and that the endpoint is signed in")

    print("ready" if ok else "not ready: fix the items marked ✗")
    return 0 if ok else 1


def cmd_generate(_: argparse.Namespace) -> int:
    from .datagen import generate

    cases = generate()
    print(f"wrote {len(cases)} cases -> {config.EVALS_DIR / 'cases.jsonl'}, "
          f"invoices -> {config.INVOICE_DIR}, database -> {config.DB_PATH}")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    from .evals import run_evals, summarize

    settings = config.load_settings(model=args.model, max_steps=args.max_steps)
    print(f"eval engine={args.engine} model={settings.model} cases={args.cases or 'all'}")
    rows, path = run_evals(args.engine, settings, args.cases, workers=args.workers)
    for r in rows:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"  {mark} {r['case_id']} {r['scenario']:<24} expected={r['expected']:<32} "
              f"got={r['got']} calls={r.get('model_calls')} {r.get('wall_ms', 0) / 1000:.0f}s"
              + (f" error={r['error']}" if r["error"] else ""))
    print(json.dumps(summarize(rows)))
    print(f"results: {path.relative_to(config.PROJECT_ROOT)}")
    return 0 if all(r["passed"] for r in rows) else 1


def cmd_run(args: argparse.Namespace) -> int:
    from .engines import get_engine

    run_agent = get_engine(args.engine)
    settings = config.load_settings(model=args.model, max_steps=args.max_steps)
    print(f"run {args.invoice} | engine={args.engine} model={settings.model} @ {settings.base_url}")
    trace = run_agent(args.invoice, settings, on_event=None if args.quiet else _print_event)
    path = trace.save()
    t = trace.totals
    print(f"status={trace.status} model_calls={t['model_calls']} tool_calls={t['tool_calls']} "
          f"tokens={t['prompt_tokens']}+{t['completion_tokens']} wall={t['wall_ms'] / 1000:.1f}s")
    if trace.decision:
        print(json.dumps(trace.decision, indent=2))
    if trace.error:
        print(f"error: {trace.error}", file=sys.stderr)
    print(f"trace: {path.relative_to(config.PROJECT_ROOT)}")
    return 0 if trace.status == "completed" else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="invoice-agent")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("generate", help="(re)build synthetic data, invoices and eval cases") \
        .set_defaults(func=cmd_generate)
    chk = sub.add_parser("check", help="preflight: settings, data and model endpoint")
    chk.add_argument("--live", action="store_true", help="also make one tiny model call")
    chk.set_defaults(func=cmd_check)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--engine", default="langgraph", help="langgraph (default) | raw")
    common.add_argument("--model", help="override LLM_MODEL")
    common.add_argument("--max-steps", type=int, help="override AGENT_MAX_STEPS")
    run = sub.add_parser("run", parents=[common], help="process one invoice")
    run.add_argument("invoice", help="e.g. data/invoices/case-001.pdf")
    run.add_argument("--quiet", action="store_true", help="no per-step output")
    run.set_defaults(func=cmd_run)
    ev = sub.add_parser("eval", parents=[common], help="run labelled cases, pass/fail")
    ev.add_argument("--cases", help="e.g. 1-5 or 1,3,7-9 (default: all)")
    ev.add_argument("--workers", type=int, default=2, help="cases run in parallel")
    ev.set_defaults(func=cmd_eval)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
