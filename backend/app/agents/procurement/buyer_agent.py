"""Buyer-side procurement subagent: negotiates with ONE seller's agent.

The main procurement graph spawns one of these per seller (in parallel). Its
`message_seller` tool is the agent-to-agent channel: it posts the message to the
shared negotiation thread, runs the seller's agent, posts the reply - every step
is streamed live to both the buyer and the seller.
"""

from __future__ import annotations

import json

from beanie import PydanticObjectId
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel, Field

from app.agents.common.builder import build_agent
from app.agents.common.checkpointer import thread_config
from app.agents.procurement import seller_agent
from app.agents.procurement.prompts import BUYER_PROMPT
from app.repositories import procurement_repository as repo
from app.schemas.procurement import PurchaseLine, QuoteLine, ThreadMessage
from app.services import procurement_events as events
from app.utils.time import time_context, utcnow

MAX_MESSAGES = 3
RECURSION_LIMIT = 16


class NegotiationContext:
    def __init__(
        self,
        run_id: PydanticObjectId,
        thread_id: PydanticObjectId,
        buyer_name: str,
        lines: list[PurchaseLine],
        seller: seller_agent.SellerContext,
    ):
        self.run_id = run_id
        self.thread_id = thread_id
        self.buyer_name = buyer_name
        self.lines = lines
        self.seller = seller
        self.messages_sent = 0
        self.summary: str | None = None


class MessageArgs(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class DropArgs(BaseModel):
    catalog_item_ids: list[str] = Field(min_length=1)
    reason: str = Field(min_length=3, max_length=300)


class FinishArgs(BaseModel):
    summary: str = Field(min_length=3, max_length=400)


async def _post(ctx: NegotiationContext, speaker: str, content: str) -> None:
    await repo.add_message(ctx.thread_id, ThreadMessage(at=utcnow(), speaker=speaker, content=content))
    await events.publish(ctx.run_id, "message", {"speaker": speaker, "content": content, "seller": ctx.seller.seller_name}, ctx.thread_id)


async def _publish_quote(ctx: NegotiationContext) -> None:
    quote = [q.model_dump() for q in ctx.seller.quote]
    await repo.update_thread(ctx.thread_id, {"quote": quote, "status": "quoted" if quote else "no_match"})
    await events.publish(ctx.run_id, "quote", {"seller": ctx.seller.seller_name, "lines": quote}, ctx.thread_id)


def build_tools(ctx: NegotiationContext) -> list[BaseTool]:
    async def message_seller(message: str) -> str:
        if ctx.messages_sent >= MAX_MESSAGES:
            return json.dumps({"error": "Message limit reached - call `finish` now."})
        ctx.messages_sent += 1
        await _post(ctx, "buyer_agent", message)
        reply = await seller_agent.respond(ctx.seller, str(ctx.thread_id), message)
        await _post(ctx, "seller_agent", reply)
        await _publish_quote(ctx)
        return json.dumps({"seller_reply": reply, "validated_quote": [q.model_dump() for q in ctx.seller.quote]}, default=str)

    async def drop_quote_lines(catalog_item_ids: list[str], reason: str) -> str:
        before = len(ctx.seller.quote)
        ctx.seller.quote = [q for q in ctx.seller.quote if q.catalog_item_id not in set(catalog_item_ids)]
        dropped = before - len(ctx.seller.quote)
        await _post(ctx, "system", f"Buyer agent excluded {dropped} quoted line(s): {reason}")
        await _publish_quote(ctx)
        return json.dumps({"dropped": dropped, "remaining": len(ctx.seller.quote)})

    async def finish(summary: str) -> str:
        ctx.summary = summary
        return json.dumps({"ok": True})

    def make(fn, name, desc, schema):
        return StructuredTool.from_function(coroutine=fn, name=name, description=desc, args_schema=schema)

    return [
        make(message_seller, "message_seller", "Send a message to the seller's agent; returns its reply and validated quote.", MessageArgs),
        make(drop_quote_lines, "drop_quote_lines", "Exclude quoted lines that are the wrong product.", DropArgs),
        make(finish, "finish", "End this negotiation with a one-sentence summary.", FinishArgs),
    ]


async def negotiate(ctx: NegotiationContext) -> list[QuoteLine]:
    items = "\n".join(f"- {l.item} | {l.quantity:g} | {l.unit or '-'}" for l in ctx.lines)
    prompt = BUYER_PROMPT.format(buyer_name=ctx.buyer_name, seller_name=ctx.seller.seller_name, items=items)
    agent = build_agent(build_tools(ctx), prompt + "\n" + time_context(), persistent=True)
    await agent.ainvoke(
        {"messages": [HumanMessage("Get a quote from this seller for the purchase list.")]},
        config=thread_config(f"buyer:{ctx.thread_id}", RECURSION_LIMIT),
    )
    if ctx.messages_sent == 0:  # the model never contacted the seller: still ask, deterministically
        await build_tools(ctx)[0].ainvoke({"message": "Please quote these items:\n" + items})
    if ctx.summary:
        await _post(ctx, "system", f"Negotiation finished: {ctx.summary}")
    return ctx.seller.quote
