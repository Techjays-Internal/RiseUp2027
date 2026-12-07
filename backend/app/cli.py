"""Run the restock agent from the command line and print the answer and the trace.

    python -m app.cli run --example E1 --no-llm                        # offline, no API key
    python -m app.cli run --example E3                                 # Pydantic AI + LLM
    python -m app.cli run --example E3 --engine raw                    # hand-written loop + LLM
    python -m app.cli run --counts eggs=10,coca-cola=2 --message "also add 2 bread" --no-llm
    python -m app.cli run --photos fridge1.jpg fridge2.jpg --message "add milk"   # vision + agent (LLM)
    python -m app.cli run --example E1 --fault apple=error --fault egg=inject   # break a tool by hand
    python -m app.cli examples                                         # list the README examples / golden cases

--fault KEYWORD=MODE makes catalogue searches containing KEYWORD fail: timeout | error | malformed | empty |
flaky (fails once, then works) | inject | inject_subtle (a product whose text tries to instruct the agent).

Searches the offline Instamart catalogue (app/core/fixtures) and never places an order.
"""

import argparse
import asyncio
import json
import mimetypes
import sys
import time
from pathlib import Path

from . import vision
from .core import planner
from .core.catalog import FaultyCatalog, FixtureCatalog
from .core.tools import ToolBox
from .core.trace import Trace, render

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from evals.cases import build, load_golden, observation  # noqa: E402


def _counts(text: str, watchlist: list[dict]) -> dict:
    items = []
    ids = {w["id"] for w in watchlist}
    for part in filter(None, (p.strip() for p in text.split(","))):
        key, _, val = part.partition("=")
        if key.strip() not in ids:
            raise SystemExit(f"Unknown item '{key}'. Grocery list ids: {sorted(ids)}")
        qty, _, conf = val.partition("@")  # eggs=3@0.4 -> count 3 with confidence 0.4
        items.append({"id": key.strip(), "quantity": int(qty), "confidence": float(conf) if conf else 0.95})
    return {"image_visibility": "clear", "items": items}


def print_answer(result: dict) -> None:
    print(f"\nANSWER  status={result['status']}  engine={result['engine']}"
          + (f"  halted: {result['halt_reason']}" if result.get("halt_reason") else ""))
    if result["summary"]:
        print(f"  {result['summary']}")
    rows = [l for l in result["lines"] if l["status"] == "in_cart"]
    for l in rows:
        p = l["product"]
        print(f"  + {p['packs']} x {p['name']} ({p['size']}) @ ₹{p['unit_price']:g} = ₹{p['line_total']:g}"
              f"   [{l['name']}: need {l['need_units']}]" + (f"  ({p['note']})" if p["note"] else ""))
        print(f"      why: {p['reason']}")
    for l in result["lines"]:
        if l["status"] == "unavailable":
            print(f"  - {l['name']}: unavailable - {l.get('note', '')}")
    for r in result["rescan"]:
        print(f"  ? {r['name']}: {r['note']}")
    if rows:
        print(f"  items total ₹{result['items_total']:g} (max ₹{result['max_order_value']:g})")
    print("  No order was placed. In the app a human confirms the cart on the dashboard or in Telegram.\n")


async def cmd_run(a) -> int:
    engine = "rules" if a.no_llm else a.engine
    if engine != "rules" and not planner.llm_available():
        print("LLM_API_KEY is not set: add it to .env or use --no-llm", file=sys.stderr)
        return 2
    golden = load_golden()
    if a.example or a.case:
        key = a.example or a.case
        case = next((c for c in golden["cases"] if key in (c["id"], c.get("example"))), None)
        if case is None:
            raise SystemExit(f"No example/case '{key}' (try: python -m app.cli examples)")
        if a.message is not None:
            case = case | {"message": a.message}
        box, _ = build(case, golden)
        print(f"Example {case.get('example') or case['id']}: {case['title']}")
        print(f"  fridge: {json.dumps(observation(case)['items'])}  visibility={case['observation']['image_visibility']}")
        print(f"  message: {case['message']!r}")
    else:
        watchlist = golden["watchlist_items"]
        trace = Trace("pending")
        if a.photos:
            if engine == "rules":
                raise SystemExit("Counting photos needs the vision LLM; use --counts with --no-llm")
            images = [(Path(p).read_bytes(), mimetypes.guess_type(p)[0] or "image/jpeg") for p in a.photos]
            t = time.perf_counter()
            obs = await vision.analyze_llm(images, watchlist)
            u = obs.get("usage", {})
            trace.model(name="fridge_vision", latency_ms=(time.perf_counter() - t) * 1000,
                        input_tokens=u.get("input_tokens", 0), output_tokens=u.get("output_tokens", 0),
                        text=", ".join(f"{i['name']}={i['quantity']}@{i['confidence']:.2f}" for i in obs["items"]))
        elif a.counts:
            obs = _counts(a.counts, watchlist)
        else:
            raise SystemExit("Give --example, --counts or --photos")
        box = ToolBox(catalog=FixtureCatalog.load(), watchlist=watchlist, observation=obs, message=a.message or "",
                      min_confidence=golden["min_confidence"], max_order_value=a.max_order_value, trace=trace)
    if a.fault:
        faults = dict(f.split("=", 1) for f in a.fault)
        box.catalog = FaultyCatalog(box.catalog, faults)
        box.tool_timeout = min(box.tool_timeout, 3.0)
        print(f"  injected faults: {faults}")
    if a.max_cost is not None:
        box.max_cost_usd = a.max_cost
    result = await planner.plan(box, engine, max_steps=a.max_steps)
    if a.json:
        print(json.dumps(result, indent=1, ensure_ascii=False, default=str))
        return 0
    print_answer(result)
    print(render(result["trace"]))
    return 0


def cmd_examples(_) -> int:
    golden = load_golden()
    for c in golden["cases"]:
        tag = c.get("example") or ""
        print(f"{c['id']:<4} {tag:<3} {c['title']}" + ("   (needs an LLM)" if c["requires_llm"] else ""))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the agent once and print the answer + trace")
    r.add_argument("--example", help="README example E1..E5")
    r.add_argument("--case", help="golden case id G01..G20")
    r.add_argument("--counts", help="fridge counts, e.g. eggs=10,coca-cola=2 (or eggs=3@0.4 for low confidence)")
    r.add_argument("--photos", nargs="+", help="fridge photos (uses the vision LLM)")
    r.add_argument("--message", help="user message, e.g. 'also add 2 bread'")
    r.add_argument("--engine", choices=planner.ENGINES, default="pydantic-ai")
    r.add_argument("--no-llm", action="store_true", help="no API key needed: rule policy on the hand-written loop")
    r.add_argument("--max-steps", type=int, default=None, help="model turns per run (default AGENT_MAX_STEPS=20)")
    r.add_argument("--max-cost", type=float, default=None, help="USD budget per run (default AGENT_MAX_COST_USD=0.10)")
    r.add_argument("--fault", action="append", help="KEYWORD=MODE, e.g. egg=timeout (repeatable)")
    r.add_argument("--max-order-value", type=float, default=500)
    r.add_argument("--json", action="store_true", help="print the full result (incl. trace) as JSON")
    sub.add_parser("examples", help="list README examples and golden cases")
    a = ap.parse_args()
    return asyncio.run(cmd_run(a)) if a.cmd == "run" else cmd_examples(a)


if __name__ == "__main__":
    sys.exit(main())
