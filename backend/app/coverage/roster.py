"""Automatic roster agent (#7) — one click, assigns every active SO a product
to focus on next, balancing product-fit, workload, and each SO's day/time
strength. Agent #4 in the family; the clearest payoff of the LangGraph choice
(many candidates, a real balance/optimise step, a greedy fallback).

    START -> build_candidates -> optimise (bounded LLM balance)
                                   -> (valid) -> finalise -> END
                                   -> (invalid, retries>=1) -> fallback_greedy -> finalise
"""

import json
from datetime import date
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .daytime import daytime_summary_for_prompt
from .llm import get_client
from .product_fit import compute_product_fit

MAX_RETRIES = 1

SYSTEM_PROMPT = """You are the field-force roster planner. You get every active \
Sales Officer, the products each is certified for with their recent \
sell-through on each, their current workload, and the day they sell best. \
Assign each SO exactly ONE product to focus on next. Rules: only assign a \
product the SO is certified for; prefer each SO's strongest-sell-through \
product; balance so popular products aren't all piled on one SO while \
others are idle; keep heavily-loaded SOs on fewer stretch products. \
Respond with ONLY: {"roster": [{"so_id": "SO-001", "sku": "SKU003"}]} — one \
entry per SO, covering every SO exactly once.
"""


class RosterState(TypedDict, total=False):
    conn: object
    candidates: dict  # so_id -> {name, load, best_day, options: [{sku, sell_through}]}
    messages: list[dict]
    retry_count: int
    parsed: dict | None
    used_fallback: bool
    roster: list[dict]


def build_candidates(state: RosterState) -> RosterState:
    from .seed import REFERENCE_DATE

    conn = state["conn"]
    fit = compute_product_fit(conn, REFERENCE_DATE)
    fit_by_so: dict[str, list] = {}
    for r in fit:
        fit_by_so.setdefault(r.so_id, []).append(r)

    sos = conn.execute(
        "SELECT so_id, name, current_load, certified_products FROM sales_officers "
        "WHERE status = 'active' ORDER BY so_id"
    ).fetchall()

    candidates = {}
    for so in sos:
        certified = set(json.loads(so["certified_products"]))
        options = sorted(
            [
                {"sku": r.sku, "sell_through": r.sell_through_rate}
                for r in fit_by_so.get(so["so_id"], [])
                if r.sku in certified
            ],
            key=lambda o: o["sell_through"],
            reverse=True,
        )
        if not options and certified:
            options = [{"sku": next(iter(certified)), "sell_through": None}]
        if not options:
            continue
        dt = daytime_summary_for_prompt(conn, so["so_id"], REFERENCE_DATE)
        candidates[so["so_id"]] = {
            "name": so["name"],
            "load": so["current_load"],
            "best_day": dt.get("best_day"),
            "options": options,
        }
    return {**state, "candidates": candidates, "retry_count": 0, "parsed": None, "used_fallback": False}


def optimise(state: RosterState) -> RosterState:
    candidates = state["candidates"]
    messages = state.get("messages")
    if messages is None:
        payload = {
            so_id: {"load": c["load"], "best_day": c["best_day"], "options": c["options"]}
            for so_id, c in candidates.items()
        }
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(payload)},
        ]
    try:
        completion = get_client().chat.completions.create(
            model=settings.gemini_model,
            response_format={"type": "json_object"},
            messages=messages,
        )
        raw = completion.choices[0].message.content or "{}"
        parsed = json.loads(raw)
        roster = parsed["roster"]
        seen = set()
        for entry in roster:
            so_id, sku = entry["so_id"], entry["sku"]
            if so_id not in candidates:
                raise ValueError(f"unknown so_id {so_id}")
            if sku not in {o["sku"] for o in candidates[so_id]["options"]}:
                raise ValueError(f"{so_id} not certified/eligible for {sku}")
            seen.add(so_id)
        if seen != set(candidates):
            raise ValueError("roster must cover every SO exactly once")
        return {**state, "messages": [*messages, {"role": "assistant", "content": raw}], "parsed": {"roster": roster}}
    except Exception as exc:
        return {
            **state,
            "messages": [*messages, {"role": "user", "content": f"Invalid: {exc}. Reply again with ONLY corrected JSON."}],
            "parsed": None,
            "retry_count": state["retry_count"] + 1,
        }


def route_after_optimise(state: RosterState) -> str:
    if state["parsed"] is not None:
        return "finalise"
    if state["retry_count"] > MAX_RETRIES:
        return "fallback_greedy"
    return "optimise"


def fallback_greedy(state: RosterState) -> RosterState:
    """Each SO on their single strongest-sell-through certified product."""
    roster = [
        {"so_id": so_id, "sku": c["options"][0]["sku"]}
        for so_id, c in state["candidates"].items()
    ]
    return {**state, "parsed": {"roster": roster}, "used_fallback": True}


def finalise(state: RosterState) -> RosterState:
    candidates = state["candidates"]
    by_so = {e["so_id"]: e["sku"] for e in state["parsed"]["roster"]}
    roster = []
    for so_id, c in candidates.items():
        sku = by_so.get(so_id, c["options"][0]["sku"])
        opt = next((o for o in c["options"] if o["sku"] == sku), c["options"][0])
        roster.append(
            {
                "so_id": so_id,
                "name": c["name"],
                "sku": sku,
                "sell_through": opt["sell_through"],
                "best_day": c["best_day"],
                "load": c["load"],
            }
        )
    roster.sort(key=lambda r: r["name"])
    return {**state, "roster": roster}


def build_graph():
    g = StateGraph(RosterState)
    g.add_node("build_candidates", build_candidates)
    g.add_node("optimise", optimise)
    g.add_node("fallback_greedy", fallback_greedy)
    g.add_node("finalise", finalise)
    g.add_edge(START, "build_candidates")
    g.add_edge("build_candidates", "optimise")
    g.add_conditional_edges(
        "optimise", route_after_optimise,
        {"optimise": "optimise", "finalise": "finalise", "fallback_greedy": "fallback_greedy"},
    )
    g.add_edge("fallback_greedy", "finalise")
    g.add_edge("finalise", END)
    return g.compile()


def run_roster_agent(conn) -> dict:
    app = build_graph()
    final = app.invoke({"conn": conn}, config={"recursion_limit": 50})
    return {"roster": final["roster"], "used_fallback": final.get("used_fallback", False)}
