import "server-only";
import { createAgent } from "@agents/shared/create-agent";
import { replyText } from "@agents/shared/result";
import type { RunTrace } from "@agents/shared/run-trace";
import { search } from "@procurement/matching";
import type { CatalogEntry } from "@procurement/ports";
import type { Agent } from "@strands-agents/sdk";
import { tool } from "@strands-agents/sdk";
import { z } from "zod";
import type { QuoteLine } from "@/lib/procurement";
import { sellerPrompt } from "./prompts";

export const SELLER = "seller_agent";
const MAX_QUOTE_LINES = 500;

export class SellerContext {
    readonly items: Map<string, CatalogEntry>;
    quote: QuoteLine[] = [];
    agent?: Agent;

    constructor(
        readonly sellerName: string,
        catalog: CatalogEntry[],
        readonly trace?: RunTrace,
    ) {
        this.items = new Map(
            catalog
                .filter((i) => i.available > 0)
                .map((i) => [i.catalog_item_id, i]),
        );
    }
}

const quoteLineInput = z.object({
    request_item: z
        .string()
        .min(1)
        .describe("Item name exactly as the buyer wrote it"),
    catalog_item_id: z.string().min(1).describe("The id from search_catalog"),
    quantity: z
        .number()
        .positive()
        .describe("Requested quantity, or your available stock if lower"),
});

export function searchCatalog(ctx: SellerContext, query: string) {
    const hits = search(query, [...ctx.items.values()]);
    return hits.length
        ? { query, candidates: hits }
        : { query, candidates: [], note: "No match in catalog." };
}

export function applyQuote(
    ctx: SellerContext,
    lines: z.infer<typeof quoteLineInput>[],
) {
    const accepted: QuoteLine[] = [];
    const rejected: { request_item: string; reason: string }[] = [];
    for (const line of lines) {
        const item = ctx.items.get(line.catalog_item_id);
        if (!item) {
            rejected.push({
                request_item: line.request_item,
                reason: "not in this catalog or out of stock",
            });
            continue;
        }
        accepted.push({
            request_item: line.request_item,
            product: item.product,
            unit: item.unit,
            unit_price: item.price,
            quantity: Math.min(line.quantity, item.available),
            catalog_item_id: item.catalog_item_id,
        });
    }
    ctx.quote = accepted;
    return {
        quoted: accepted,
        rejected,
        note: "Prices are catalog list prices.",
    };
}

export function buildSellerTools(ctx: SellerContext) {
    const searchCatalogTool = tool({
        name: "search_catalog",
        description:
            "Find products in your catalog that match an item name. Returns candidates with price and available stock.",
        inputSchema: z.object({
            query: z.string().min(1).max(120).describe("The buyer's item name"),
        }),
        callback: ({ query }) => searchCatalog(ctx, query),
    });

    const submitQuote = tool({
        name: "submit_quote",
        description:
            "Submit your quote. Each line is validated against your catalog: price comes from the catalog and quantity is capped at available stock. Replaces any earlier quote.",
        inputSchema: z.object({
            lines: z.array(quoteLineInput).max(MAX_QUOTE_LINES),
        }),
        callback: ({ lines }) => applyQuote(ctx, lines),
    });

    return [searchCatalogTool, submitQuote];
}

export function buildSellerAgent(ctx: SellerContext) {
    return createAgent({
        name: SELLER,
        label: `${SELLER}:${ctx.sellerName}`,
        description: `Sales agent for ${ctx.sellerName}: quotes from its catalog at list price.`,
        systemPrompt: sellerPrompt(ctx.sellerName),
        tools: buildSellerTools(ctx),
        skillsDir:
            "orchestrator/subagents/procurement/subagents/buyer/subagents/seller/skills",
        trace: ctx.trace,
    });
}

export async function sellerRespond(ctx: SellerContext, buyerMessage: string) {
    ctx.agent ??= buildSellerAgent(ctx);
    const reply = replyText(await ctx.agent.invoke(buyerMessage));
    return reply || "Sorry, I couldn't prepare a quote.";
}
