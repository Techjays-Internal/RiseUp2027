"""A seller's agent: answers a buyer agent's request for quote from that seller's catalog.

Prices and stock come from the catalog, enforced in code (`submit_quote` validates every
line). Each negotiation thread is its own LangGraph thread (`seller:{thread_id}`), so
follow-up questions keep context.
"""

from __future__ import annotations

import json

from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.common.builder import build_agent, last_turn
from app.agents.common.checkpointer import thread_config
from app.agents.procurement import matching
from app.agents.procurement.prompts import SELLER_PROMPT
from app.models.procurement import CatalogItemDocument
from app.schemas.procurement import QuoteLine
from app.utils.time import time_context

RECURSION_LIMIT = 30  # one search per item + submit + reply


class SellerContext:
    def __init__(self, seller_name: str, catalog: list[CatalogItemDocument]):
        self.seller_name = seller_name
        self.items = {
            str(i.id): {
                "catalog_item_id": str(i.id),
                "product": i.product,
                "unit": i.unit,
                "price": i.price,
                "available": round(i.stock - i.reserved, 3),
            }
            for i in catalog
            if i.stock - i.reserved > 0
        }
        self.quote: list[QuoteLine] = []


class SearchArgs(BaseModel):
    query: str = Field(min_length=1, max_length=120, description="The buyer's item name")


class QuoteRequestLine(BaseModel):
    request_item: str = Field(description="Item name exactly as the buyer wrote it")
    catalog_item_id: str
    quantity: float = Field(gt=0)


class QuoteArgs(BaseModel):
    lines: list[QuoteRequestLine] = Field(max_length=500)


def build_tools(ctx: SellerContext) -> list[BaseTool]:
    async def search_catalog(query: str) -> str:
        hits = matching.search(query, list(ctx.items.values()))
        return json.dumps({"query": query, "candidates": hits} if hits else {"query": query, "candidates": [], "note": "No match in catalog."})

    async def submit_quote(lines: list) -> str:
        accepted, rejected = [], []
        for raw in lines:
            line = QuoteRequestLine.model_validate(raw)
            item = ctx.items.get(line.catalog_item_id)
            if item is None:
                rejected.append({"request_item": line.request_item, "reason": "not in this catalog or out of stock"})
                continue
            qty = min(line.quantity, item["available"])
            accepted.append(
                QuoteLine(
                    request_item=line.request_item,
                    product=item["product"],
                    unit=item["unit"],
                    unit_price=item["price"],  # list price from the catalog, never from the model
                    quantity=qty,
                    catalog_item_id=line.catalog_item_id,
                )
            )
        ctx.quote = accepted
        return json.dumps(
            {"quoted": [q.model_dump() for q in accepted], "rejected": rejected, "note": "Prices are catalog list prices."},
            default=str,
        )

    return [
        StructuredTool.from_function(coroutine=search_catalog, name="search_catalog", description="Find catalog products matching an item name.", args_schema=SearchArgs),
        StructuredTool.from_function(coroutine=submit_quote, name="submit_quote", description="Submit the quote (validated against catalog price and stock).", args_schema=QuoteArgs),
    ]


async def respond(ctx: SellerContext, thread_key: str, buyer_message: str) -> str:
    """One turn: the seller's agent reads the buyer agent's message and replies."""
    agent = build_agent(
        build_tools(ctx),
        SELLER_PROMPT.format(seller_name=ctx.seller_name) + "\n" + time_context(),
        persistent=True,
    )
    state = await agent.ainvoke(
        {"messages": [HumanMessage(buyer_message)]},
        config=thread_config(f"seller:{thread_key}", RECURSION_LIMIT),
    )
    reply, _ = last_turn(state["messages"])
    return reply or "Sorry, I couldn't prepare a quote."
