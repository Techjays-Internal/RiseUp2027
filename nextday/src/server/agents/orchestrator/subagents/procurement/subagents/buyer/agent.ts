import "server-only";
import { createAgent } from "@agents/shared/create-agent";
import type { RunTrace } from "@agents/shared/run-trace";
import type { ProcurementPorts } from "@procurement/ports";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import type { PurchaseLine, QuoteLine, Speaker } from "@/lib/procurement";
import { buyerPrompt } from "./prompts";
import { type SellerContext, sellerRespond } from "./subagents/seller/agent";

export const BUYER = "buyer_agent";
export const MAX_MESSAGES = 3;

export class NegotiationContext {
    messagesSent = 0;
    summary?: string;

    constructor(
        readonly ports: ProcurementPorts,
        readonly runId: string,
        readonly threadId: string,
        readonly sellerId: string,
        readonly buyerName: string,
        readonly lines: PurchaseLine[],
        readonly seller: SellerContext,
        readonly trace?: RunTrace,
    ) {}

    get thread() {
        return { id: this.threadId, sellerId: this.sellerId };
    }
}

export const itemList = (lines: PurchaseLine[]) =>
    lines
        .map((l) => `- ${l.item} | ${l.quantity} | ${l.unit ?? "-"}`)
        .join("\n");

async function post(
    ctx: NegotiationContext,
    speaker: Speaker,
    content: string,
) {
    await ctx.ports.addMessage(ctx.threadId, {
        at: new Date().toISOString(),
        speaker,
        content,
    });
    await ctx.ports.publish(
        ctx.runId,
        "message",
        { speaker, content, seller: ctx.seller.sellerName },
        ctx.thread,
    );
}

async function publishQuote(ctx: NegotiationContext) {
    const quote: QuoteLine[] = ctx.seller.quote;
    await ctx.ports.updateThread(ctx.threadId, {
        quote,
        status: quote.length ? "quoted" : "no_match",
    });
    await ctx.ports.publish(
        ctx.runId,
        "quote",
        { seller: ctx.seller.sellerName, lines: quote },
        ctx.thread,
    );
}

export async function messageSeller(ctx: NegotiationContext, message: string) {
    if (ctx.messagesSent >= MAX_MESSAGES)
        return { error: "Message limit reached. Call `finish` now." };
    ctx.messagesSent += 1;
    await post(ctx, "buyer_agent", message);
    const reply = await sellerRespond(ctx.seller, message);
    await post(ctx, "seller_agent", reply);
    await publishQuote(ctx);
    return { seller_reply: reply, validated_quote: ctx.seller.quote };
}

export function buildBuyerTools(ctx: NegotiationContext) {
    const messageSellerTool = tool({
        name: "message_seller",
        description:
            "Send a message to the seller's agent. Returns its reply and the validated quote.",
        inputSchema: z.object({ message: z.string().min(1).max(4000) }),
        callback: ({ message }) => messageSeller(ctx, message),
    });

    const dropQuoteLines = tool({
        name: "drop_quote_lines",
        description:
            "Exclude quoted lines that are the wrong product, by catalog item id, with a short reason.",
        inputSchema: z.object({
            catalog_item_ids: z.array(z.string()).min(1),
            reason: z.string().min(3).max(300),
        }),
        callback: async ({ catalog_item_ids, reason }) => {
            const before = ctx.seller.quote.length;
            const drop = new Set(catalog_item_ids);
            ctx.seller.quote = ctx.seller.quote.filter(
                (q) => !drop.has(q.catalog_item_id),
            );
            const dropped = before - ctx.seller.quote.length;
            await post(
                ctx,
                "system",
                `Buyer agent excluded ${dropped} quoted line(s): ${reason}`,
            );
            await publishQuote(ctx);
            return { dropped, remaining: ctx.seller.quote.length };
        },
    });

    const finish = tool({
        name: "finish",
        description: "End this negotiation with a one-sentence summary.",
        inputSchema: z.object({ summary: z.string().min(3).max(400) }),
        callback: ({ summary }) => {
            ctx.summary = summary;
            return { ok: true };
        },
    });

    return [messageSellerTool, dropQuoteLines, finish];
}

export async function negotiate(ctx: NegotiationContext): Promise<QuoteLine[]> {
    const items = itemList(ctx.lines);
    const agent = createAgent({
        name: BUYER,
        label: `${BUYER}:${ctx.seller.sellerName}`,
        description: `Procurement subagent for ${ctx.buyerName}, negotiating with ${ctx.seller.sellerName}.`,
        systemPrompt: buyerPrompt(ctx.buyerName, ctx.seller.sellerName, items),
        tools: buildBuyerTools(ctx),
        skillsDir: "orchestrator/subagents/procurement/subagents/buyer/skills",
        trace: ctx.trace,
    });
    await agent.invoke("Get a quote from this seller for the purchase list.");
    if (ctx.messagesSent === 0)
        await messageSeller(ctx, `Please quote these items:\n${items}`);
    if (ctx.summary)
        await post(ctx, "system", `Negotiation finished: ${ctx.summary}`);
    return ctx.seller.quote;
}
