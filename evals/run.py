"""Golden-set eval runner: pass/fail checks on routing, tool use, constraints and grounding.

    uv run python evals/run.py               # all cases
    uv run python evals/run.py -k cart       # only cases whose id contains "cart"

Runs the real agent (real LLM via .env, MCP server in-process). The store is reset before
each case and each case gets its own chat session. Results go to evals/results/latest.{json,md};
every turn's full trace is saved to traces/<id>.json.

Checks per turn (from "expect" in cases.json), plus three that always run:
    intent            router picked this specialist
    tools_include     all of these tools were called      tools_any   at least one of these
    tools_exclude     none of these were called ("*" = no tools at all)
    cards             these UI cards were returned (product-grid, compare, cart, orders)
    max_price         every search used max_price <= N and every product shown costs <= N
    reply_any         the reply contains one of these phrases (case-insensitive)
    cart_not_empty / orders_unchanged   store state after the turn
    always: non-empty reply · step limit not hit · grounded (every product/order id in the
            reply came from a tool result in this chat)
"""

import argparse
import asyncio
import json
import logging
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")
logging.disable(logging.INFO)

from app.agent import ShoppingAgent, llm_problem
from app.tracing import add_check
from mcp_server import store
from mcp_server.server import mcp

ID_RE = re.compile(r"\b(B0[0-9A-Z]{8}|ORD-\d{4})\b")


def check_turn(expect: dict, result: dict, seen_text: str, orders_before: int) -> list[str]:
    """Return the failed checks (empty list = pass)."""
    fails = []
    called = [c["name"] for c in result["tool_calls"]]
    cards = [c["resourceUri"].rsplit("/", 1)[-1].removesuffix(".html") for c in result["ui"]]
    reply = result["reply"] or ""

    if not reply.strip():
        fails.append("empty reply")
    if result.get("step_limit"):
        fails.append("hit the step limit")
    invented = sorted(set(ID_RE.findall(reply)) - set(ID_RE.findall(seen_text)))
    if invented:
        fails.append(f"ungrounded ids in reply: {invented}")

    if "intent" in expect and result["intent"] != expect["intent"]:
        fails.append(f"intent {result['intent']} != {expect['intent']}")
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
    if expect.get("cart_not_empty") and not store.cart()["items"]:
        fails.append("cart is empty")
    if expect.get("orders_unchanged") and len(store.orders()) != orders_before:
        fails.append("an order was placed")
    return fails


def setup_store(setup: dict) -> None:
    store.reset()
    in_stock = [p["id"] for p in store.PRODUCTS.values() if p["stock"] > 2 and p["category"] != "Gaming"]
    for pid in in_stock[: setup.get("cart", 0)]:
        store.add_to_cart(pid)


async def run_case(agent: ShoppingAgent, case: dict) -> dict:
    setup_store(case.get("setup", {}))
    session = f"eval-{case['id']}-{int(time.time())}"
    seen_text, turns = "", []
    for turn in case["turns"]:
        orders_before = len(store.orders())
        started = time.time()
        result, trace = await agent.run(session, turn["say"])
        seen_text += " ".join(c["output"] for c in result["tool_calls"])
        fails = check_turn(turn.get("expect", {}), result, seen_text, orders_before)
        if result.get("error"):
            fails.insert(0, f"error: {result['error'][:200]}")
        add_check(trace, "eval", case["id"], passed=not fails, detail="; ".join(fails) or "all checks passed")
        trace.save()  # the saved trace now carries its eval result
        summary = trace.summary()
        turns.append({"say": turn["say"], "intent": result["intent"], "tools": [c["name"] for c in result["tool_calls"]],
                      "reply": result["reply"], "fails": fails, "trace_id": trace.id,
                      "latency_ms": round((time.time() - started) * 1000), "llm_calls": summary["llm_calls"],
                      "tokens": summary["tokens"]})
    return {"id": case["id"], "about": case["about"], "passed": all(not t["fails"] for t in turns), "turns": turns}


def write_report(results: list[dict], out: Path, name: str) -> str:
    turns = [t for r in results for t in r["turns"]]
    passed = sum(r["passed"] for r in results)
    lat = sorted(t["latency_ms"] for t in turns)
    stats = {
        "cases": len(results), "passed": passed, "pass_rate": round(passed / max(len(results), 1), 3),
        "turns": len(turns), "avg_latency_ms": round(sum(lat) / max(len(lat), 1)),
        "p95_latency_ms": lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else 0,
        "total_tokens": sum(t["tokens"] for t in turns), "llm_calls": sum(t["llm_calls"] for t in turns),
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.json").write_text(json.dumps({"run_at": time.strftime("%Y-%m-%d %H:%M"), **stats,
                                                 "results": results}, indent=1))
    lines = [f"# Eval results ({time.strftime('%Y-%m-%d %H:%M')})", "",
             (f"**{passed}/{len(results)} cases passed** ({stats['pass_rate']:.0%}) · {len(turns)} turns · "
              f"avg {stats['avg_latency_ms'] / 1000:.1f} s/turn (p95 {stats['p95_latency_ms'] / 1000:.1f} s) · "
              f"{stats['total_tokens']:,} tokens · {stats['llm_calls']} LLM calls"), "",
             "| Case | Result | Turns: intent → tools | Latency | Tokens | Failed checks |", "|---|---|---|---|---|---|"]
    for r in results:
        path = "<br>".join(f"{t['intent']} → {', '.join(t['tools']) or '—'}" for t in r["turns"])
        fails = "<br>".join(f for t in r["turns"] for f in t["fails"]) or ""
        lines.append(f"| `{r['id']}` | {'PASS' if r['passed'] else '**FAIL**'} | {path} | "
                     f"{sum(t['latency_ms'] for t in r['turns']) / 1000:.1f} s | {sum(t['tokens'] for t in r['turns']):,} | {fails} |")
    (out / f"{name}.md").write_text("\n".join(lines) + "\n")
    return lines[2]


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-k", default="", help="only cases whose id contains this")
    args = parser.parse_args()
    cases = [c for c in json.loads((ROOT / "evals" / "cases.json").read_text()) if args.k in c["id"]]
    if problem := llm_problem():
        sys.exit(problem)
    agent = ShoppingAgent(mcp)
    results = []
    for case in cases:
        r = await run_case(agent, case)
        results.append(r)
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"{mark}  {case['id']:<24} " + " | ".join(
            f"{t['intent']} → {','.join(t['tools']) or '-'} ({t['latency_ms'] / 1000:.0f}s)" for t in r["turns"]), flush=True)
        for t in r["turns"]:
            for f in t["fails"]:
                print(f"        - {f}", flush=True)
    # a filtered run (-k) never overwrites the full results
    print("\n" + write_report(results, ROOT / "evals" / "results", "partial" if args.k else "latest"))
    sys.exit(0 if all(r["passed"] for r in results) else 1)


if __name__ == "__main__":
    asyncio.run(main())
