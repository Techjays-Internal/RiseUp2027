import "server-only";
import type { RunTrace } from "@agents/shared/run-trace";
import {
    decide as cheapestMix,
    rationale,
    type SellerQuote,
} from "@procurement/optimizer";
import type {
    ProcurementPorts,
    ProcurementRunInput,
    SellerRef,
} from "@procurement/ports";
import type { Decision, OrderLine, PurchaseLine } from "@/lib/procurement";
import { NegotiationContext, negotiate } from "./subagents/buyer/agent";
import { SellerContext } from "./subagents/buyer/subagents/seller/agent";

export const PROCUREMENT = "procurement";
export const MAX_SELLERS = 10;
export const NEGOTIATION_CONCURRENCY = 4;

export interface ProcurementState {
    runId: string;
    buyerId: string;
    buyerName: string;
    lines: PurchaseLine[];
    sellers: SellerRef[];
    quotes: SellerQuote[];
    decision: Decision | null;
    orderIds: string[];
}

export interface GraphDeps {
    ports: ProcurementPorts;
    trace?: RunTrace;
}

export async function findSellers(
    state: ProcurementState,
    { ports }: GraphDeps,
) {
    const ids = await ports.sellersWithStock(state.buyerId, MAX_SELLERS);
    const sellers = await Promise.all(
        ids.map(async (id) => ({ id, name: await ports.displayName(id) })),
    );
    await ports.updateRun(state.runId, { sellerIds: ids });
    await ports.publish(state.runId, "sellers_found", {
        sellers: sellers.map((s) => s.name),
    });
    return { sellers };
}

export async function negotiateWith(
    state: ProcurementState,
    seller: SellerRef,
    { ports, trace }: GraphDeps,
): Promise<SellerQuote[]> {
    const threadId = await ports.createThread({
        runId: state.runId,
        buyerId: state.buyerId,
        sellerId: seller.id,
        buyerName: state.buyerName,
        sellerName: seller.name,
    });
    const thread = { id: threadId, sellerId: seller.id };
    await ports.publish(
        state.runId,
        "subagent_spawned",
        { seller: seller.name },
        thread,
    );
    let quote: SellerQuote["lines"];
    try {
        const catalog = await ports.availableCatalog(seller.id);
        const ctx = new NegotiationContext(
            ports,
            state.runId,
            threadId,
            seller.id,
            state.buyerName,
            state.lines,
            new SellerContext(seller.name, catalog, trace),
            trace,
        );
        quote = await negotiate(ctx);
    } catch (error) {
        console.error(
            `[procurement] negotiation with ${seller.name} failed:`,
            error,
        );
        await ports.updateThread(threadId, { status: "failed" });
        await ports.publish(
            state.runId,
            "thread_closed",
            {
                seller: seller.name,
                status: "failed",
                error: String((error as Error).message).slice(0, 200),
            },
            thread,
        );
        return [];
    }
    const status = quote.length ? "quoted" : "no_match";
    await ports.updateThread(threadId, { status });
    await ports.publish(
        state.runId,
        "thread_closed",
        { seller: seller.name, status, quoted_items: quote.length },
        thread,
    );
    return [{ seller_id: seller.id, seller_name: seller.name, lines: quote }];
}

async function inPool<T, R>(
    items: T[],
    limit: number,
    work: (item: T) => Promise<R>,
) {
    const results: R[] = new Array(items.length);
    let next = 0;
    const lanes = Array.from(
        { length: Math.min(limit, items.length) },
        async () => {
            while (next < items.length) {
                const index = next++;
                results[index] = await work(items[index]);
            }
        },
    );
    await Promise.all(lanes);
    return results;
}

export async function fanOut(state: ProcurementState, deps: GraphDeps) {
    if (!state.sellers.length) return { quotes: [] };
    const merged = await inPool(
        state.sellers,
        NEGOTIATION_CONCURRENCY,
        (seller) => negotiateWith(state, seller, deps),
    );
    return { quotes: merged.flat() };
}

export async function decide(state: ProcurementState, { ports }: GraphDeps) {
    const decision = cheapestMix(state.lines, state.quotes);
    decision.rationale = rationale(decision, state.sellers.length);
    await ports.publish(state.runId, "decision", { ...decision });
    return { decision };
}

export async function placeOrders(
    state: ProcurementState,
    { ports }: GraphDeps,
) {
    const decision = state.decision as Decision;
    const bySeller = new Map<string, Decision["lines"]>();
    for (const line of decision.lines)
        bySeller.set(line.seller_id, [
            ...(bySeller.get(line.seller_id) ?? []),
            line,
        ]);

    const orderIds: string[] = [];
    for (const [sellerId, lines] of bySeller) {
        const orderLines: OrderLine[] = [];
        for (const line of lines) {
            if (!(await ports.reserve(line.catalog_item_id, line.quantity))) {
                decision.unfilled.push({
                    item: line.item,
                    quantity_missing: line.quantity,
                    reason: `${line.seller_name} ran out before ordering.`,
                });
                continue;
            }
            orderLines.push({
                catalog_item_id: line.catalog_item_id,
                product: line.product,
                unit: line.unit,
                quantity: line.quantity,
                unit_price: line.unit_price,
                line_total: line.line_total,
            });
        }
        if (!orderLines.length) continue;
        const total =
            Math.round(orderLines.reduce((n, l) => n + l.line_total, 0) * 100) /
            100;
        const sellerName = lines[0].seller_name;
        const orderId = await ports.createOrder({
            runId: state.runId,
            buyerId: state.buyerId,
            sellerId,
            buyerName: state.buyerName,
            sellerName,
            lines: orderLines,
            total,
        });
        orderIds.push(orderId);
        await ports.publish(state.runId, "order_placed", {
            order_id: orderId,
            seller: sellerName,
            total,
            items: orderLines.length,
        });
    }
    return { orderIds, decision };
}

export async function runProcurementGraph(
    input: ProcurementRunInput,
    deps: GraphDeps,
) {
    let state: ProcurementState = {
        runId: input.runId,
        buyerId: input.buyerId,
        buyerName: await deps.ports.displayName(input.buyerId),
        lines: input.lines,
        sellers: [],
        quotes: [],
        decision: null,
        orderIds: [],
    };
    state = { ...state, ...(await findSellers(state, deps)) };
    state = { ...state, ...(await fanOut(state, deps)) };
    state = { ...state, ...(await decide(state, deps)) };
    state = { ...state, ...(await placeOrders(state, deps)) };
    return state;
}
