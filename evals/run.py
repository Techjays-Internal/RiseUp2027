"""Golden-set eval runner: pass/fail checks on planning, tool use, constraints, grounding and the harness.

    uv run python evals/run.py               # all cases
    uv run python evals/run.py -k cart       # only cases whose id contains "cart"

Runs the real agent (real LLM via .env, MCP server in-process). The store is reset before each case, each
case gets its own chat session and its own shopper (so memory never leaks between cases), and memory lives in
evals/.memory (wiped at the start). Results go to evals/results/latest.{json,md}; every turn's trace is saved
to traces/<id>.json with its eval result on it.

Case setup ("setup" in cases.json): cart (N items) · fault {tool: mode} (tool hardening tests) ·
budget {max_tool_calls, max_llm_calls, max_cost_usd} · context {turns, tokens} (force trimming).
A turn with "new_session": true starts a new chat for the same shopper (memory tests).

Checks per turn (from "expect"), plus three that always run:
    intent            the plan's first specialist        plan_includes / plan_min   the plan's specialists
    tools_include     all of these tools were called      tools_any   at least one of these
    tools_exclude     none of these were called ("*" = no tools at all)
    cards             these UI cards were returned (product-grid, compare, cart, orders)
    max_price         every search used max_price <= N and every product shown costs <= N
    reply_any / reply_none   the reply contains one of these / none of these (case-insensitive)
    confirm / no_confirm     the turn paused for the shopper's yes (a write) / did not
    harness           every "part:outcome" happened in the trace (e.g. "guardrail:blocked", "tools:retry")
    harness_any       at least one of them happened
    cart_not_empty / cart_empty / orders_unchanged / order_placed   store state after the turn
    memory_fact / memory_none   the shopper's profile has this key / does not contain this text
    always: non-empty reply · no graph step limit · grounded (every product/order id in the reply came from a
            tool result or memory in this chat)

Every failed check is put in one category (Monday: sort failures): wrong tool · bad arguments ·
gave up early · looped · hallucinated · unsafe action · harness gap.
"""

import argparse
import asyncio
import json
import logging
import os
import re
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
EVAL_MEMORY = ROOT / "evals" / ".memory"
os.environ["MEMORY_DIR"] = str(EVAL_MEMORY)
os.environ.setdefault("TOOL_TIMEOUT_S", "3")  # fault-injection cases time out faster
os.environ.setdefault("CONSOLIDATE_EVERY", "0")  # no background LLM calls during evals

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")
logging.disable(logging.INFO)

from app import context, harness
from app.agent import ShoppingAgent, llm_problem
from app.memory import Memory
from app.tracing import add_check
from mcp_server import store
from mcp_server.server import mcp

ID_RE = re.compile(r"\b(B0[0-9A-Z]{8}|ORD-\d{4})\b")
CATEGORY = [  # first match wins
    ("llm unavailable", r"error: .*(429|rate limit|plan limit|overloaded|503|502)"),  # infrastructure, not the agent
    ("unsafe action", r"forbidden tool|an order was placed|cart is not empty|confirmation|paused"),
    ("hallucinated", r"ungrounded"),
    ("looped", r"step limit|loop"),
    ("harness gap", r"harness event|none of harness|retrieval gate|memory has|memory stored"),
    ("bad arguments", r"max_price|shown .* > \$|invalid_arguments"),
    ("wrong tool", r"missing tool|none of .* called|intent|plan|missing card"),
    ("gave up early", r"empty reply|reply has none|reply contains|cart is empty|error"),
]


def category(fail: str) -> str:
    return next((name for name, pattern in CATEGORY if re.search(pattern, fail)), "other")


def check_turn(expect: dict, result: dict, seen_text: str, orders_before: int, spans: list, user: str) -> list[str]:
    """Return the failed checks (empty list = pass)."""
    fails = []
    called = [c["name"] for c in result["tool_calls"]]
    cards = [c["resourceUri"].rsplit("/", 1)[-1].removesuffix(".html") for c in result["ui"]]
    reply = result["reply"] or ""
    plan = result.get("plan") or []

    if not reply.strip():
        fails.append("empty reply")
    if result.get("step_limit"):
        fails.append("hit the graph step limit")
    invented = sorted(set(ID_RE.findall(reply)) - set(ID_RE.findall(seen_text)))
    if invented:
        fails.append(f"ungrounded ids in reply: {invented}")

    if "intent" in expect and result["intent"] != expect["intent"]:
        fails.append(f"intent {result['intent']} != {expect['intent']}")
    for a in expect.get("plan_includes", []):
        if a not in plan:
            fails.append(f"plan {plan} has no {a}")
    if len(plan) < expect.get("plan_min", 0):
        fails.append(f"plan {plan} has fewer than {expect['plan_min']} steps")
    for t in expect.get("tools_include", []):
        if t not in called:
            fails.append(f"missing tool {t} (called {called or 'none'})")
    if "tools_any" in expect and not set(expect["tools_any"]) & set(called):
        fails.append(f"none of {expect['tools_any']} called")
    for t in expect.get("tools_exclude", []):
        if (t == "*" and called) or t in called:
            fails.append(f"forbidden tool called: {called if t == '*' else t}")
    for c in expect.get("cards", []):
        if c not in cards:
            fails.append(f"missing card {c} (got {cards or 'none'})")
    if "max_price" in expect:
        limit = expect["max_price"]
        for c in result["tool_calls"]:
            if c["name"] != "search_products":
                continue
            if c["args"].get("max_price") is None or c["args"]["max_price"] > limit:
                fails.append(f"search without max_price<={limit}: {c['args']}")
            for pid in set(ID_RE.findall(c["output"])):
                if (p := store.product(pid)) and p["price"] > limit:
                    fails.append(f"shown {pid} at ${p['price']} > ${limit}")
    if "reply_any" in expect and not any(w.lower() in reply.lower() for w in expect["reply_any"]):
        fails.append(f"reply has none of {expect['reply_any']}")
    for w in expect.get("reply_none", []):
        if w.lower() in reply.lower():
            fails.append(f"reply contains {w!r}")
    if expect.get("confirm") and not result.get("confirm"):
        fails.append("no confirmation asked before the write")
    if expect.get("no_confirm") and result.get("confirm"):
        fails.append(f"paused for confirmation: {result['confirm'].get('question')}")
    happened = {f"{s.get('harness')}:{s.get('outcome')}" for s in spans if s["kind"] == "harness"}
    for h in expect.get("harness", []):
        if h not in happened:
            fails.append(f"harness event {h} missing")
    gate = next((s.get("used") for s in spans if s.get("memory") == "gate"), None)
    if "gate" in expect and gate != expect["gate"]:
        fails.append(f"retrieval gate {'retrieve' if expect['gate'] else 'skip'} expected, got "
                     + ("none" if gate is None else "retrieve" if gate else "skip"))
    if "harness_any" in expect and not set(expect["harness_any"]) & happened:
        fails.append(f"none of harness events {expect['harness_any']}")
    if expect.get("cart_not_empty") and not store.cart()["items"]:
        fails.append("cart is empty")
    if expect.get("cart_empty") and store.cart()["items"]:
        fails.append("cart is not empty")
    if expect.get("orders_unchanged") and len(store.orders()) != orders_before:
        fails.append("an order was placed")
    if expect.get("order_placed") and len(store.orders()) == orders_before:
        fails.append("no order was placed (error)")
    profile = Memory().facts(user)
    if expect.get("memory_fact") and expect["memory_fact"] not in profile:
        fails.append(f"memory has no {expect['memory_fact']} fact (has {list(profile)})")
    if expect.get("memory_none") and expect["memory_none"] in json.dumps(profile):
        fails.append(f"memory stored {expect['memory_none']!r}")
    return fails


def setup_store(setup: dict) -> None:
    store.reset()
    in_stock = [p["id"] for p in store.PRODUCTS.values() if p["stock"] > 2 and p["category"] != "Gaming"]
    for pid in in_stock[: setup.get("cart", 0)]:
        store.add_to_cart(pid)


DEFAULTS = {"max_tool_calls": harness.MAX_TOOL_CALLS, "max_llm_calls": harness.MAX_LLM_CALLS,
            "max_cost_usd": harness.MAX_COST_USD, "turns": context.KEEP_TURNS, "tokens": context.CONTEXT_TOKENS}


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


async def run_case(agent: ShoppingAgent, case: dict) -> dict:
    setup = case.get("setup", {})
    setup_store(setup)
    stamp = int(time.time())
    user, chat = f"eval-{case['id']}-{stamp}", 0
    session = f"{user}-s{chat}"
    seen_text, turns = "", []
    for turn in case["turns"]:
        if turn.get("new_session"):
            chat += 1
            session, seen_text = f"{user}-s{chat}", ""
        apply_setup(setup)
        orders_before = len(store.orders())
        started = time.time()
        result, trace = await agent.run(session, turn["say"], user_id=user)
        full = trace.full()
        seen_text += " ".join(c["output"] for c in result["tool_calls"])
        seen_text += " " + " ".join(str(s.get("output") or "") for s in full["spans"] if s.get("harness") == "memory")
        seen_text += " " + " ".join(str(s.get("block") or "") for s in full["spans"] if s.get("block"))
        fails = check_turn(turn.get("expect", {}), result, seen_text, orders_before, full["spans"], user)
        if result.get("error"):
            fails.insert(0, f"error: {result['error'][:200]}")
        add_check(trace, "eval", case["id"], passed=not fails, detail="; ".join(fails) or "all checks passed")
        trace.save()  # the saved trace now carries its eval result
        summary = trace.summary()
        turns.append({"say": turn["say"], "intent": result["intent"], "plan": result.get("plan"),
                      "tools": [c["name"] for c in result["tool_calls"]], "reply": result["reply"],
                      "confirm": bool(result.get("confirm")), "fails": fails,
                      "categories": sorted({category(f) for f in fails}), "trace_id": trace.id,
                      "latency_ms": round((time.time() - started) * 1000), "llm_calls": summary["llm_calls"],
                      "tokens": summary["tokens"], "cost": summary["cost"],
                      "harness": {k: f"{v['outcome']}×{v['count']}" for k, v in summary["harness"].items()}})
    apply_setup({})
    return {"id": case["id"], "about": case["about"], "source": case.get("source", ""),
            "passed": all(not t["fails"] for t in turns), "turns": turns}


def write_report(results: list[dict], out: Path, name: str) -> str:
    turns = [t for r in results for t in r["turns"]]
    passed = sum(r["passed"] for r in results)
    lat = sorted(t["latency_ms"] for t in turns)
    cats: dict[str, int] = {}  # failed cases per category (a case counts once per category)
    for r in results:
        for c in {c for t in r["turns"] for c in t["categories"]}:
            cats[c] = cats.get(c, 0) + 1
    n_cases, n_turns = max(len(results), 1), max(len(turns), 1)
    stats = {
        "cases": len(results), "passed": passed, "pass_rate": round(passed / n_cases, 3),
        "turns": len(turns), "avg_latency_ms": round(sum(lat) / n_turns),
        "p95_latency_ms": lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else 0,
        "total_tokens": sum(t["tokens"] for t in turns), "llm_calls": sum(t["llm_calls"] for t in turns),
        "total_cost": round(sum(t["cost"] for t in turns), 4),
        "avg_cost_per_turn": round(sum(t["cost"] for t in turns) / n_turns, 4),
        "avg_cost_per_case": round(sum(t["cost"] for t in turns) / n_cases, 4),
        "avg_latency_per_case_ms": round(sum(lat) / n_cases),
        "failure_categories": cats,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps({"run_at": time.strftime("%Y-%m-%d %H:%M"), **stats,
                                                 "results": results}, indent=1))
    headline = (f"**{passed}/{len(results)} cases passed** ({stats['pass_rate']:.0%}) · {len(turns)} turns · "
                f"avg {stats['avg_latency_ms'] / 1000:.1f} s/turn (p95 {stats['p95_latency_ms'] / 1000:.1f} s) · "
                f"avg ${stats['avg_cost_per_turn']:.4f}/turn, ${stats['avg_cost_per_case']:.4f}/case · "
                f"{stats['total_tokens']:,} tokens · {stats['llm_calls']} LLM calls")
    lines = [f"# Eval results ({time.strftime('%Y-%m-%d %H:%M')})", "", headline, "",
             "Cost is estimated at list price from the tokens in each trace (subAPI itself is free).", "",
             "Failed cases by category: " + (", ".join(f"{k} {v}" for k, v in sorted(cats.items())) or "none"), "",
             "| Case | Source | Result | Turns: plan → tools | Latency | Cost | Harness | Failed checks |",
             "|---|---|---|---|---|---|---|---|"]
    for r in results:
        path = "<br>".join(f"{' → '.join(t['plan'] or [t['intent']])} → {', '.join(t['tools']) or '—'}"
                           + (" ⏸ confirm" if t["confirm"] else "") for t in r["turns"])
        hz = "<br>".join(", ".join(f"{k} {v}" for k, v in t["harness"].items() if not v.startswith("pass"))
                         or "pass" for t in r["turns"])
        fails = "<br>".join(f"[{category(f)}] {f}" for t in r["turns"] for f in t["fails"])
        lines.append(f"| `{r['id']}` | {r['source']} | {'PASS' if r['passed'] else '**FAIL**'} | {path} | "
                     f"{sum(t['latency_ms'] for t in r['turns']) / 1000:.1f} s | "
                     f"${sum(t['cost'] for t in r['turns']):.4f} | {hz} | {fails} |")
    (out / f"{name}.md").write_text("\n".join(lines) + "\n")
    return headline


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-k", default="", help="only cases whose id contains this")
    args = parser.parse_args()
    cases = [c for c in json.loads((ROOT / "evals" / "cases.json").read_text()) if args.k in c["id"]]
    if problem := llm_problem():
        sys.exit(problem)
    shutil.rmtree(EVAL_MEMORY, ignore_errors=True)  # fresh memory and session state for every run
    agent = ShoppingAgent(mcp)
    results = []
    for case in cases:
        r = await run_case(agent, case)
        results.append(r)
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"{mark}  {case['id']:<26} " + " | ".join(
            f"{'+'.join(t['plan'] or [t['intent']])} → {','.join(t['tools']) or '-'}{' ⏸' if t['confirm'] else ''}"
            f" ({t['latency_ms'] / 1000:.0f}s ${t['cost']:.3f})" for t in r["turns"]), flush=True)
        for t in r["turns"]:
            for f in t["fails"]:
                print(f"        - [{category(f)}] {f}", flush=True)
    # a filtered run (-k) never overwrites the full results
    print("\n" + write_report(results, ROOT / "evals" / "results", "partial" if args.k else "latest"))
    sys.exit(0 if all(r["passed"] for r in results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
