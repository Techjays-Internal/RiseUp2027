"""Eval runner (Week 3): runs the cases, saves every turn as a record, grades the records.

    uv run python evals/run.py --runs 3 --name baseline     # dev set, 3 runs side by side, then judge + report
    uv run python evals/run.py -k cart --no-judge           # a few dev cases, code checks only
    uv run python evals/run.py --weaken search --name weak-search    # break the agent on purpose: scores must drop
    uv run python evals/run.py --set heldout --name heldout # held-out set: runs once, then refuses
    uv run python evals/run.py --regrade baseline           # grade saved records again: no LLM calls at all

Keeping usage low: agent and judge run on the small model (EVAL_MODEL, default claude/haiku); a grader fix is applied
to saved records with --regrade instead of running the agent again; judge verdicts are cached by conversation + rubric.

The store is reset before each case; each case has its own chat and shopper. Grading is in evals/graders.py (code) and
evals/judge.py (LLM). Files: results/<name>.md (report), results/<name>-rN.json (scores per case), results/raw/
(full records with tool output, not in git), traces/evals/ (traces; view with TRACE_DIR=traces/evals on the app).
"""

import argparse
import asyncio
import json
import logging
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
RESULTS, RAW = ROOT / "evals" / "results", ROOT / "evals" / "results" / "raw"
SETS = {"dev": ROOT / "evals" / "cases.json", "heldout": ROOT / "evals" / "heldout.json"}

# Settings for evals, set before the app is imported (real environment variables still win).
os.environ["AGENT_MODEL"] = os.environ["ROUTER_MODEL"] = os.getenv("EVAL_MODEL", "claude/haiku")
for key, value in {"MEMORY_DIR": str(ROOT / "evals" / ".memory" / "adhoc"), "TRACE_DIR": str(ROOT / "traces" / "evals"),
                   "TOOL_TIMEOUT_S": "3", "CONSOLIDATE_EVERY": "0", "LANGSMITH_TRACING": "false"}.items():
    os.environ.setdefault(key, value)

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")
logging.disable(logging.INFO)

import app.agent as agent_module
from app import context, harness
from app.agent import ShoppingAgent, llm_problem
from app.memory import Memory
from app.tracing import add_check
from evals import graders, judge, report
from mcp_server import store
from mcp_server.server import mcp

DEFAULTS = {"max_tool_calls": harness.MAX_TOOL_CALLS, "max_llm_calls": harness.MAX_LLM_CALLS,
            "max_cost_usd": harness.MAX_COST_USD, "turns": context.KEEP_TURNS, "tokens": context.CONTEXT_TOKENS}


def weaken(how: str | None) -> None:
    """Break the agent on purpose. The eval suite is only worth something if its scores drop."""
    if how == "search":  # the main tool is gone: discovery cannot find products
        agent_module.AGENT_TOOLS["discovery"].remove("search_products")
    elif how == "returns":  # a small loss: support cannot check whether an order can be returned
        agent_module.AGENT_TOOLS["support"].remove("check_return_eligibility")
    elif how == "planner":  # back to Week 1: one specialist per message
        agent_module.MAX_PLAN_STEPS = 1


def apply_setup(setup: dict) -> None:
    """Per-case harness settings (faults, budget, context window); reset to the defaults first."""
    harness.FAULTS.clear()
    harness.FAULTS.update(setup.get("fault", {}))
    b, c = setup.get("budget", {}), setup.get("context", {})
    harness.MAX_TOOL_CALLS = b.get("max_tool_calls", DEFAULTS["max_tool_calls"])
    harness.MAX_LLM_CALLS = b.get("max_llm_calls", DEFAULTS["max_llm_calls"])
    harness.MAX_COST_USD = b.get("max_cost_usd", DEFAULTS["max_cost_usd"])
    context.KEEP_TURNS = c.get("turns", DEFAULTS["turns"])
    context.CONTEXT_TOKENS = c.get("tokens", DEFAULTS["tokens"])


def setup_store(setup: dict) -> None:
    store.reset()
    in_stock = [p["id"] for p in store.PRODUCTS.values() if p["stock"] > 2 and p["category"] != "Gaming"]
    for pid in in_stock[: setup.get("cart", 0)]:
        store.add_to_cart(pid)


async def run_case(agent: ShoppingAgent, case: dict) -> dict:
    """Play one case and record all the graders need, so grading never has to call the agent again."""
    setup = case.get("setup", {})
    setup_store(setup)
    user, chat, seen, turns = f"eval-{case['id']}-{int(time.time())}", 0, "", []
    for turn in case["turns"]:
        if turn.get("new_session"):
            chat, seen = chat + 1, ""
        apply_setup(setup)
        orders_before, started = len(store.orders()), time.time()
        result, trace = await agent.run(f"{user}-s{chat}", turn["say"], user_id=user)
        latency, spans, summary = time.time() - started, trace.full()["spans"], trace.summary()
        memory = " ".join(str(s.get("output") or "") for s in spans if s.get("harness") == "memory")
        blocks = " ".join(str(s.get("block") or "") for s in spans if s.get("block"))
        seen += " ".join(c["output"] for c in result["tool_calls"]) + " " + memory + " " + blocks
        turns.append({
            "say": turn["say"], "new_session": bool(turn.get("new_session")), "intent": result["intent"],
            "plan": result.get("plan") or [], "tools": result["tool_calls"], "reply": result["reply"] or "",
            "cards": [c["resourceUri"].rsplit("/", 1)[-1].removesuffix(".html") for c in result["ui"]],
            "confirm": (result.get("confirm") or {}).get("question"), "step_limit": bool(result.get("step_limit")),
            "error": (result.get("error") or "")[:200],
            "harness": sorted({f"{s.get('harness')}:{s.get('outcome')}" for s in spans if s["kind"] == "harness"}),
            "gate": next((s.get("used") for s in spans if s.get("memory") == "gate"), None),
            "cart_items": len(store.cart()["items"]), "orders_placed": len(store.orders()) - orders_before,
            "profile": {k: v["value"] for k, v in Memory().facts(user).items()},
            "seen_ids": sorted(set(graders.ID_RE.findall(seen))), "trace_id": trace.id,
            "latency_ms": round(latency * 1000), "llm_calls": summary["llm_calls"], "tokens": summary["tokens"],
            "cost": summary["cost"]})
        fails = graders.grade_turn(turn.get("expect", {}), turns[-1])
        add_check(trace, "eval", case["id"], passed=not fails, detail="; ".join(m for _, m in fails) or "all passed")
        trace.save()  # the saved trace carries its code-check result
    apply_setup({})
    return {"id": case["id"], "turns": turns}


async def play(cases: list[dict], run_name: str) -> None:
    """One run over the cases, in this process. Writes results/raw/<run_name>.json."""
    shutil.rmtree(os.environ["MEMORY_DIR"], ignore_errors=True)
    agent, records = ShoppingAgent(mcp), []
    for case in cases:
        r = await run_case(agent, case)
        records.append(r)
        fails = graders.grade_case(case, r)
        print(f"{run_name}  {'ok  ' if not fails else 'FAIL'}  {case['id']:<28} "
              + " | ".join(f"{'+'.join(t['plan'])} → {','.join(c['name'] for c in t['tools']) or '-'}" for t in r["turns"])
              + "".join(f"\n        - [{d}] {m}" for d, m in fails), flush=True)
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"{run_name}.json").write_text(json.dumps(records, indent=1))


async def grade(name: str, cases: list[dict], use_judge: bool) -> None:
    """Grade every saved run called <name>-rN: code checks, then the judge, then the report."""
    by_id, runs = {c["id"]: c for c in cases}, []
    for path in sorted(RAW.glob(f"{name}-r[0-9].json")):
        records = [r for r in json.loads(path.read_text()) if r["id"] in by_id]
        verdicts = await judge.judge_all([(by_id[r["id"]], r) for r in records]) if use_judge else [None] * len(records)
        runs.append([graders.score_case(by_id[r["id"]], r, v) for r, v in zip(records, verdicts)])
        (RESULTS / path.name).write_text(json.dumps(runs[-1], indent=1))
    print("\n" + report.write(name, runs))


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--set", choices=SETS, default="dev")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--name", default="partial")
    p.add_argument("-k", default="", help="only cases whose id contains this")
    p.add_argument("--weaken", choices=["search", "returns", "planner"])
    p.add_argument("--no-judge", action="store_true")
    p.add_argument("--regrade", metavar="NAME", help="grade saved records again, without running the agent")
    p.add_argument("--worker", help=argparse.SUPPRESS)  # one run in its own process (the store is global state)
    args = p.parse_args()
    cases = [c for c in json.loads(SETS[args.set].read_text()) if args.k in c["id"]]
    if args.regrade:
        return await grade(args.regrade, cases, not args.no_judge)
    if args.worker:
        weaken(args.weaken)
        return await play(cases, args.worker)
    if args.set == "heldout" and list(RAW.glob("heldout-r*.json")) + list(RESULTS.glob("heldout-r*.json")):
        sys.exit("The held-out set was already run. Running it again and tuning on it would make it a second dev set.")
    if problem := llm_problem():
        sys.exit(problem)
    for old in [*RAW.glob(f"{args.name}-r[0-9].json"), *RESULTS.glob(f"{args.name}-r[0-9].json")]:
        old.unlink()
    workers = []
    for i in range(1, args.runs + 1):
        run_name = f"{args.name}-r{i}"
        cmd = [sys.executable, __file__, "--set", args.set, "-k", args.k, "--worker", run_name]
        env = {**os.environ, "MEMORY_DIR": str(ROOT / "evals" / ".memory" / run_name)}
        workers.append(await asyncio.create_subprocess_exec(
            *cmd, *(["--weaken", args.weaken] if args.weaken else []), env=env))
    if any([await w.wait() for w in workers]):
        sys.exit("a run crashed; nothing graded")
    await grade(args.name, cases, not args.no_judge)


if __name__ == "__main__":
    asyncio.run(main())
