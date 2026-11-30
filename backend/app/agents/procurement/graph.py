"""Procurement orchestrator - an explicit LangGraph StateGraph.

    START -> find_sellers --(Send per seller: the swarm)--> negotiate (x N, parallel)
                         \\-(no sellers)------------------> decide
          negotiate -> decide -> place_orders -> END

Each `negotiate` branch spawns a buyer subagent that talks to that seller's agent.
Quotes are merged by a reducer; the decision and order placement are deterministic.
"""

from __future__ import annotations

import asyncio
import logging
import operator
from typing import Annotated, TypedDict

from beanie import PydanticObjectId
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from app.agents.procurement import buyer_agent, optimizer, seller_agent
from app.models.procurement import NegotiationThreadDocument, OrderDocument
from app.repositories import business_profile_repository, catalog_repository, order_repository
from app.repositories import procurement_repository as repo
from app.repositories import user_repository
from app.schemas.procurement import Decision, OrderLine, PurchaseLine
from app.services import procurement_events as events

log = logging.getLogger(__name__)

MAX_SELLERS = 10
NEGOTIATION_CONCURRENCY = asyncio.Semaphore(4)  # the LLM gateway also queues calls


class ProcurementState(TypedDict):
    run_id: PydanticObjectId
    buyer_id: PydanticObjectId
    buyer_name: str
    lines: list[PurchaseLine]
    sellers: list[dict]
    quotes: Annotated[list[dict], operator.add]  # merged from parallel branches
    decision: Decision | None
    order_ids: list[PydanticObjectId]


async def display_name(user_id: PydanticObjectId) -> str:
    profile = await business_profile_repository.get(user_id)
    if profile and profile.business_name:
        return profile.business_name
    user = await user_repository.get(str(user_id))
    return user.email.split("@")[0] if user else "Seller"


# ---- nodes -----------------------------------------------------------------------------------


async def find_sellers(state: ProcurementState) -> dict:
    ids = (await catalog_repository.seller_ids_with_stock(exclude=state["buyer_id"]))[:MAX_SELLERS]
    sellers = [{"id": sid, "name": await display_name(sid)} for sid in ids]
    await repo.update_run(state["run_id"], {"seller_ids": ids})
    await events.publish(state["run_id"], "sellers_found", {"sellers": [s["name"] for s in sellers]})
    return {"sellers": sellers}


def fan_out(state: ProcurementState):
    if not state["sellers"]:
        return "decide"
    return [Send("negotiate", {**state, "seller": s}) for s in state["sellers"]]


async def negotiate(state: dict) -> dict:
    seller = state["seller"]
    thread = await repo.create_thread(
        NegotiationThreadDocument(
            run_id=state["run_id"],
            buyer_id=state["buyer_id"],
            seller_id=seller["id"],
            buyer_name=state["buyer_name"],
            seller_name=seller["name"],
        )
    )
    await events.publish(state["run_id"], "subagent_spawned", {"seller": seller["name"]}, thread.id)
    async with NEGOTIATION_CONCURRENCY:
        try:
            catalog = await catalog_repository.available_for_seller(seller["id"])
            ctx = buyer_agent.NegotiationContext(
                state["run_id"], thread.id, state["buyer_name"], state["lines"],
                seller_agent.SellerContext(seller["name"], catalog),
            )  # fmt: skip
            quote = await buyer_agent.negotiate(ctx)
        except Exception as exc:
            log.exception("Negotiation with %s failed", seller["name"])
            await repo.update_thread(thread.id, {"status": "failed"})
            await events.publish(state["run_id"], "thread_closed", {"seller": seller["name"], "status": "failed", "error": str(exc)[:200]}, thread.id)
            return {"quotes": []}
    status = "quoted" if quote else "no_match"
    await repo.update_thread(thread.id, {"status": status})
    await events.publish(state["run_id"], "thread_closed", {"seller": seller["name"], "status": status, "quoted_items": len(quote)}, thread.id)
    return {
        "quotes": [
            {"seller_id": str(seller["id"]), "seller_name": seller["name"], "lines": [q.model_dump() for q in quote]}
        ]
    }


async def decide(state: ProcurementState) -> dict:
    decision = optimizer.decide(state["lines"], state["quotes"])
    decision.rationale = optimizer.rationale(decision, len(state["sellers"]))
    await events.publish(state["run_id"], "decision", decision.model_dump(mode="json"))
    return {"decision": decision}


async def place_orders(state: ProcurementState) -> dict:
    decision: Decision = state["decision"]
    by_seller: dict[str, list] = {}
    for line in decision.lines:
        by_seller.setdefault(line.seller_id, []).append(line)

    order_ids: list[PydanticObjectId] = []
    for seller_id, lines in by_seller.items():
        order_lines: list[OrderLine] = []
        for l in lines:  # noqa: E741
            item_id = PydanticObjectId(l.catalog_item_id)
            if not await catalog_repository.reserve(item_id, l.quantity):  # stock changed since the quote
                decision.unfilled.append({"item": l.item, "quantity_missing": l.quantity, "reason": f"{l.seller_name} ran out before ordering."})
                continue
            order_lines.append(
                OrderLine(catalog_item_id=str(item_id), product=l.product, unit=l.unit, quantity=l.quantity, unit_price=l.unit_price, line_total=l.line_total)
            )
        if not order_lines:
            continue
        order = await order_repository.create(
            OrderDocument(
                run_id=state["run_id"],
                buyer_id=state["buyer_id"],
                seller_id=PydanticObjectId(seller_id),
                buyer_name=state["buyer_name"],
                seller_name=lines[0].seller_name,
                lines=order_lines,
                total=round(sum(ol.line_total for ol in order_lines), 2),
            )
        )
        order_ids.append(order.id)
        await events.publish(
            state["run_id"], "order_placed",
            {"order_id": str(order.id), "seller": order.seller_name, "total": order.total, "items": len(order_lines)},
        )  # fmt: skip
    return {"order_ids": order_ids, "decision": decision}


# ---- graph ---------------------------------------------------------------------------------------


def build_graph():
    g = StateGraph(ProcurementState)
    g.add_node("find_sellers", find_sellers)
    g.add_node("negotiate", negotiate)
    g.add_node("decide", decide)
    g.add_node("place_orders", place_orders)
    g.add_edge(START, "find_sellers")
    g.add_conditional_edges("find_sellers", fan_out, ["negotiate", "decide"])
    g.add_edge("negotiate", "decide")
    g.add_edge("decide", "place_orders")
    g.add_edge("place_orders", END)
    return g.compile()


GRAPH = build_graph()
