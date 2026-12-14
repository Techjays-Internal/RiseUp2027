"""Run the agent on one ticket against a fresh copy of the synthetic store.

Usage: support-resolver <ticket_or_case.json> [--approve | --deny] [--keep-db]
                       [--loop {langgraph,multi,raw}]
       support-resolver resume <run_id> (--approve | --deny) [--note TEXT] [--keep-db]

With no --approve/--deny the LangGraph agent pauses at a gated action (exit 0), keeps
runs/<run_id>.db and writes runs/<run_id>.pause.json; `resume` continues it from runs/checkpoints.db.
A resumed segment that stops with anything but a final reply or another pause keeps the store, marks
the pause file "resumed_with_error" and cannot be resumed again (the decision was already applied).
--loop multi (router + specialists) needs --approve or --deny: it resumes in-process only.

Accepts a bare ticket ({"from", "subject", "body"}) or a case file with a
"ticket" key (its "seed_overrides" are applied to the fresh store).
Requires SubAPI (or another OpenAI-compatible endpoint) configured in .env.
"""

import argparse
import json
import re
import sqlite3
import sys
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from support_resolver.agent.agent_langgraph import resume_langgraph
from support_resolver.config import load_settings
from support_resolver.harness.pause import PendingApproval, read_pause_file, write_pause_file
from support_resolver.store.db import connect
from support_resolver.tools import make_context
from support_resolver.trace.tracer import Tracer
from support_resolver.session import AGENTS, PAUSING, make_approver, make_client, run_case  # noqa: F401


def load_input(path: Path | str) -> tuple[dict, dict | None]:
    data = json.loads(Path(path).read_text())
    if "ticket" in data:
        return data["ticket"], data.get("seed_overrides")
    return data, None


def RUN_ID_NOW() -> str:  # noqa: N802 (a patchable clock for tests)
    return f"{datetime.now():%Y%m%d-%H%M%S}"


def make_model():
    """The LangGraph chat model; None builds the default from settings (tests patch this)."""
    return None


def _open_checkpointer(runs_dir: Path):
    runs_dir.mkdir(parents=True, exist_ok=True)
    # LangGraph runs tools on worker threads, so the connection must be shareable.
    conn = sqlite3.connect(runs_dir / "checkpoints.db", check_same_thread=False)
    return conn, SqliteSaver(conn)


def _print_pending(items: list[dict]) -> None:
    """One line per pending approval: what the reviewer is deciding and why it needs review."""
    for item in items:
        p = item["payload"]
        total = p.get("cumulative_total")
        total_s = f" (cumulative ${total:.2f})" if total is not None else ""
        print(f"          #{item['approval_id']} {p['action']} {p['order_id']} ${p['amount']:.2f}{total_s}: "
              f"{p.get('policy_summary', '')} Reason: {p.get('reason', '')}")


def _print_summary(run_id: str, result, paths: list[Path]) -> None:
    t = result.totals
    cost = f"${t['cost_usd']:.4f}" if t["cost_usd"] is not None else "n/a"
    print(f"Outcome:  {result.outcome}  (stop: {result.stop_reason}, steps: {result.steps})")
    print(f"Reply:    {result.reply or '(none)'}")
    print(f"Totals:   {t['model_calls']} model calls, {t['tool_calls']} tool calls, "
          f"{t['prompt_tokens']}+{t['completion_tokens']} tokens, {t['latency_ms']} ms, {cost}")
    for path in paths:
        print(f"Trace:    {path}   (view: uv run support-resolver-trace {path.stem})")
    if result.stop_reason == "paused":
        n = len(result.pending)
        print(f"Paused:   {n} approval(s) pending. "
              f'Resume: uv run support-resolver resume {run_id} --approve|--deny [--note "..."]')
        _print_pending([asdict(x) for x in result.pending])


def _exit_code(result) -> int:
    return 0 if result.stop_reason in ("final", "paused") else 1


def resume_main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="support-resolver resume", description="Resume a paused run.")
    p.add_argument("run_id")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--approve", action="store_const", const="approve", dest="decision")
    g.add_argument("--deny", action="store_const", const="deny", dest="decision")
    p.add_argument("--note", default=None, help="reviewer note recorded with the decision")
    p.add_argument("--keep-db", action="store_true", help="keep runs/<run_id>.db for inspection")
    a = p.parse_args(argv)

    settings = load_settings()
    pause_path = settings.runs_dir / f"{a.run_id}.pause.json"
    if not pause_path.exists():
        print(f"No paused run {a.run_id}.")
        return 1
    data = read_pause_file(pause_path)
    if data.get("status") == "resumed":
        print(f"Run {a.run_id} was already resumed by {data.get('resumed_by')}.")
        return 1
    if data.get("status") == "resumed_with_error":
        # The decision was already applied before the segment stopped, so resuming again could act twice.
        print(f"Run {a.run_id} was resumed by {data.get('resumed_by')} but stopped with {data.get('stop_reason')}; "
              f"the decision has been applied, so it cannot be resumed again (store kept at {data['db_path']}).")
        return 1
    db_path = Path(data["db_path"])
    if not db_path.exists():
        print(f"The store for run {a.run_id} is missing ({db_path}).")
        return 1

    seg_id = f"{a.run_id}-resume"
    n = 1
    while (settings.runs_dir / f"{seg_id}.jsonl").exists():
        n += 1
        seg_id = f"{a.run_id}-resume-{n}"
    pending = [PendingApproval(**item) for item in data["pending"]]
    decisions = {item.approval_id: (a.decision, a.note) for item in pending}
    print(f"Resuming: {a.run_id} with --{a.decision} for {len(pending)} approval(s):")
    _print_pending(data["pending"])
    conn = connect(db_path)
    cp_conn, checkpointer = _open_checkpointer(settings.runs_dir)
    try:
        tracer = Tracer(seg_id, settings.runs_dir, model=settings.model)
        ctx = make_context(conn, data["from"], None, tool_timeout_s=settings.tool_timeout_s)
        result = resume_langgraph(data["thread_id"], pending, decisions, ctx, settings, tracer,
                                  model=make_model(), checkpointer=checkpointer,
                                  resumed_from=data.get("last_run_id", a.run_id), ticket={"from": data["from"]})
    except ValueError as e:  # the checkpoint is not waiting on these approvals: change nothing
        print(f"Run {a.run_id} cannot be resumed: {e}.")
        return 1
    finally:
        conn.close()
        cp_conn.close()
    if result.stop_reason == "paused":
        data.update(pending=[asdict(x) for x in result.pending], last_run_id=seg_id, status="paused")
    elif result.stop_reason == "final":
        data.update(status="resumed", resumed_by=seg_id)
        if not a.keep_db:
            db_path.unlink(missing_ok=True)
    else:
        # The decision was applied but the segment did not finish: keep the store for inspection.
        data.update(status="resumed_with_error", resumed_by=seg_id, stop_reason=result.stop_reason)
    write_pause_file(pause_path, data)
    _print_summary(a.run_id, result, [tracer.path])
    if data["status"] == "resumed_with_error":
        print(f"Store:    kept at {db_path} (stopped with {result.stop_reason}; this run cannot be resumed again)")
    return _exit_code(result)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "resume":
        return resume_main(argv[1:])
    return run_main(argv)


def run_main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description="Resolve one support ticket.")
    p.add_argument("ticket", help="ticket or case JSON file")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--approve", action="store_const", const="approve", dest="decision",
                   help="simulate a reviewer who approves anything that needs approval")
    g.add_argument("--deny", action="store_const", const="deny", dest="decision",
                   help="simulate a reviewer who denies anything that needs approval")
    p.add_argument("--keep-db", action="store_true", help="keep runs/<run_id>.db for inspection")
    p.add_argument("--loop", choices=sorted(AGENTS), default="langgraph",
                   help="agent implementation (default: langgraph)")
    a = p.parse_args(argv)
    if a.loop == "multi" and a.decision is None:
        # The multi loop is resumed only in-process; `support-resolver resume` continues LangGraph runs.
        print("Error:    the multi loop needs a decision for gated actions: pass --approve or --deny.")
        return 2

    settings = load_settings()
    ticket, overrides = load_input(a.ticket)
    slug = re.sub(r"[^a-z0-9]+", "-", Path(a.ticket).stem.lower()).strip("-")
    run_id = f"{RUN_ID_NOW()}-{slug}"
    cp_conn = checkpointer = None
    if a.loop == "langgraph" and a.decision is None:
        cp_conn, checkpointer = _open_checkpointer(settings.runs_dir)
    elif a.loop == "raw" and a.decision is None:
        print("Note:     the raw loop does not pause; gated actions are not approved.")
    try:
        run = run_case(ticket, overrides, a.decision, settings, run_id, agent=a.loop, keep_db=a.keep_db,
                       keep_if_paused=a.loop == "langgraph", checkpointer=checkpointer,
                       model=make_model() if a.loop in PAUSING else None)
    finally:
        if cp_conn is not None:
            cp_conn.close()
    result = run.result
    if result.stop_reason == "paused" and a.loop == "langgraph":  # only LangGraph runs can be resumed later
        write_pause_file(settings.runs_dir / f"{run_id}.pause.json", {
            "run_id": run_id, "thread_id": result.thread_id or run_id,
            "db_path": str((settings.runs_dir / f"{run_id}.db").resolve()), "from": ticket["from"],
            "model": settings.model, "pending": [asdict(x) for x in result.pending], "status": "paused",
        })
    _print_summary(run_id, result, run.trace_paths)
    return _exit_code(result)


if __name__ == "__main__":
    sys.exit(main())
