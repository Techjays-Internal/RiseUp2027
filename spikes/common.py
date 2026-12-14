"""Shared scaffolding for the framework spikes (throwaway, not wired into the CLI).

Both spikes reuse the real store, policy and tools: only the loop changes.
"""

import json
import re
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx

from support_resolver.agent.outcome import derive_outcome
from support_resolver.cli import load_input
from support_resolver.config import load_settings
from support_resolver.policy.rules import needs_approval, refund_amount, refund_eligibility
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import ToolContext, make_context
from support_resolver.tools.registry import order_items, owned_order, refunded_so_far
from support_resolver.trace.tracer import Tracer

RUNS = Path("runs/spikes")


@dataclass
class Run:
    run_id: str
    ticket: dict
    ctx: ToolContext
    tracer: Tracer
    db_path: Path


def start_run(framework: str, case_path: str, decision: str | None) -> Run:
    """Fresh store + context + tracer. The approver is left as None: the framework pause decides."""
    settings = load_settings()
    ticket, overrides = load_input(case_path)
    slug = re.sub(r"[^a-z0-9]+", "-", Path(case_path).stem.lower()).strip("-")
    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{framework}-{slug}-{decision or 'none'}"
    db_path = build_db(RUNS / f"{run_id}.db", overrides)
    if framework == "langgraph":
        # LangGraph's ToolNode runs sync tools in a thread pool (parallel calls run concurrently).
        conn = sqlite3.connect(db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
    else:
        conn = connect(db_path)
    ctx = make_context(conn, ticket["from"], approver=None)
    tracer = Tracer(run_id, RUNS, model=settings.model)
    tracer.event("run_start", ticket=ticket, model=settings.model, framework=framework)
    return Run(run_id, ticket, ctx, tracer, db_path)


def refund_needs_approval(ctx: ToolContext, args: dict) -> bool:
    """Dry run of issue_refund's limit check, so the framework can pause *before* the tool runs.

    The tool still enforces the limit itself; this only decides whether to interrupt.
    """
    o = owned_order(ctx, str(args.get("order_id", "")))
    if o is None:
        return False
    prior = refunded_so_far(ctx, o["id"])
    if not refund_eligibility(o, prior, ctx.today).eligible:
        return False
    try:
        amount = refund_amount(order_items(ctx, o["id"]), args.get("item_ids"), o["total"], prior)
    except ValueError:
        return False
    return needs_approval(prior + amount)


def finish(run: Run, stop_reason: str, **extra) -> dict:
    outcome = derive_outcome(run.ctx.actions)
    db = {t: [dict(r) for r in run.ctx.conn.execute(f"SELECT * FROM {t}")] for t in ("refunds", "approval_requests", "replies")}
    end = {"outcome": outcome, "stop_reason": stop_reason, "actions": run.ctx.actions,
           "totals": run.tracer.totals(), **extra}
    run.tracer.event("run_end", **end)
    replies = [a["message"] for a in run.ctx.actions if a["type"] == "reply"]
    print(f"Outcome:  {outcome}  (stop: {stop_reason})")
    print(f"Reply:    {replies[-1] if replies else '(none)'}")
    print(f"DB:       refunds={[(r['order_id'], r['amount']) for r in db['refunds']]} "
          f"approvals={[(r['order_id'], r['amount'], r['decision']) for r in db['approval_requests']]} "
          f"replies={len(db['replies'])}")
    t = run.tracer.totals()
    print(f"Totals:   {t['model_calls']} model calls, {t['tool_calls']} tool calls, "
          f"{t['prompt_tokens']}+{t['completion_tokens']} tokens, {t['latency_ms']} ms, ${t['cost_usd']}")
    print(f"Trace:    {run.tracer.path}")
    return end


REQUEST_LOG = RUNS / "requests.jsonl"


def logging_http_client(framework: str, async_: bool = True):
    """httpx client that records which top-level fields each request sends and SubAPI's ignored-params header."""
    REQUEST_LOG.parent.mkdir(parents=True, exist_ok=True)

    def on_request(req):
        try:
            body = json.loads(req.content or b"{}")
        except Exception:
            body = {}
        entry = {"framework": framework, "url": str(req.url), "fields": sorted(body),
                 "extras": {k: body[k] for k in body if k not in ("messages", "tools", "model")},
                 "tool_keys": sorted({k for t in body.get("tools", []) for k in t.get("function", {})})}
        with REQUEST_LOG.open("a") as f:
            f.write(json.dumps(entry) + "\n")

    def on_response(resp):
        with REQUEST_LOG.open("a") as f:
            f.write(json.dumps({"framework": framework, "status": resp.status_code,
                                "ignored": resp.headers.get("x-subapi-ignored-params")}) + "\n")

    if async_:
        async def areq(r): on_request(r)
        async def aresp(r): on_response(r)
        return httpx.AsyncClient(timeout=150, event_hooks={"request": [areq], "response": [aresp]})
    return httpx.Client(timeout=150, event_hooks={"request": [on_request], "response": [on_response]})


def parse_args(argv=None):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("case")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--approve", action="store_const", const="approve", dest="decision")
    g.add_argument("--deny", action="store_const", const="deny", dest="decision")
    return p.parse_args(argv if argv is not None else sys.argv[1:])
