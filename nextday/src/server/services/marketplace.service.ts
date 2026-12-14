import "server-only";
import { join } from "node:path";
import { executeProcurementRun, hasRunSlot } from "@procurement/run";
import { HttpError } from "@server/http/errors";
import {
    toCatalogItem,
    toOrder,
    toProcurementEvent,
    toPurchaseList,
    toThread,
} from "@server/mappers/procurement.mapper";
import type { ProcurementRunDoc } from "@server/models/procurement-run.model";
import { publishLive } from "@server/realtime/bus";
import { catalogRepository as catalogs } from "@server/repositories/catalog.repository";
import { orderRepository as orders } from "@server/repositories/order.repository";
import { procurementRepository as procurement } from "@server/repositories/procurement.repository";
import { runInBackground } from "@server/utils/background";
import {
    DataError,
    parseCatalog,
    parsePurchaseList,
} from "@server/utils/marketplace-parse";
import type {
    CatalogSummary,
    CatalogUploadResult,
    OrderAction,
    OrderStatus,
    ProcurementRunListItem,
    ProcurementRunView,
} from "@/lib/procurement";
import { ROUTES } from "@/lib/routes";
import { notify } from "./notification.service";
import {
    displayName,
    mongoProcurementPorts,
} from "./procurement-ports.service";

export const TRACE_DIR = join(process.cwd(), "traces", "procurement");

const TRANSITIONS: Record<
    OrderAction,
    { from: OrderStatus[]; to: OrderStatus }
> = {
    confirm: { from: ["placed"], to: "confirmed" },
    ship: { from: ["confirmed"], to: "shipped" },
    reject: { from: ["placed", "confirmed"], to: "rejected" },
};

function parsed<T>(parse: () => T) {
    try {
        return parse();
    } catch (error) {
        if (error instanceof DataError)
            throw new HttpError(400, "validation_error", error.message);
        throw error;
    }
}

export async function getCatalog(userId: string): Promise<CatalogSummary> {
    const items = (await catalogs.listForSeller(userId)).map(toCatalogItem);
    return {
        seller_name: await displayName(userId),
        item_count: items.length,
        items,
        updated_at: items.length
            ? (items
                  .map((i) => i.updated_at)
                  .sort()
                  .at(-1) ?? null)
            : null,
    };
}

export async function uploadCatalog(
    userId: string,
    file: { filename: string; content: string },
): Promise<CatalogUploadResult> {
    const { rows, warnings } = parsed(() =>
        parseCatalog(file.filename, file.content),
    );
    const result = await catalogs.replaceCatalog(userId, rows);
    return {
        ...result,
        warnings: [...warnings, ...result.warnings],
        catalog: await getCatalog(userId),
    };
}

export async function listPurchaseLists(userId: string) {
    return (await procurement.listsForUser(userId)).map(toPurchaseList);
}

export async function uploadPurchaseList(
    userId: string,
    file: { filename: string; content: string },
) {
    const { lines, warnings } = parsed(() =>
        parsePurchaseList(file.filename, file.content),
    );
    return toPurchaseList(
        await procurement.createList(userId, {
            filename: file.filename,
            lines,
            warnings,
        }),
    );
}

export async function resolvePurchaseList(userId: string, name?: string) {
    const lists = await procurement.listsForUser(userId);
    if (!lists.length)
        return { ok: false as const, reason: "none" as const, lists: [] };
    if (name) {
        const needle = name.trim().toLowerCase();
        const match =
            lists.find((l) => String(l._id) === name.trim()) ??
            lists.find((l) => l.filename.toLowerCase() === needle) ??
            lists.find((l) => l.filename.toLowerCase().includes(needle));
        return match
            ? { ok: true as const, list: match }
            : {
                  ok: false as const,
                  reason: "not_found" as const,
                  lists: lists.map((l) => l.filename),
              };
    }
    if (lists.length === 1) return { ok: true as const, list: lists[0] };
    return {
        ok: false as const,
        reason: "ambiguous" as const,
        lists: lists.map((l) => l.filename),
    };
}

export async function startRun(
    userId: string,
    listId: string,
    chatSessionId?: string,
) {
    const list = await procurement.getList(userId, listId);
    if (!list)
        throw new HttpError(
            404,
            "not_found",
            "That purchase list doesn't exist.",
        );
    if (!hasRunSlot()) {
        throw new HttpError(
            409,
            "conflict",
            "Two procurement runs are already in progress. Try again when one finishes.",
        );
    }
    const run = await procurement.createRun({
        buyerId: userId,
        list,
        chatSessionId,
    });
    const runId = String(run._id);
    runInBackground("procurement", async () => {
        const result = await executeProcurementRun(
            { runId, buyerId: userId, lines: list.lines },
            mongoProcurementPorts,
            {
                tracePath: join(TRACE_DIR, `${runId}.jsonl`),
            },
        );
        const decision = result.ok ? result.state.decision : null;
        await notify(userId, {
            tone: result.ok ? "success" : "warning",
            title: result.ok
                ? "Procurement finished"
                : "Procurement couldn't finish",
            body: result.ok
                ? `${result.state.orderIds.length} order(s) placed for ${list.filename}. Total ${decision?.total ?? 0}.`
                : `The run for ${list.filename} stopped because of a server error.`,
            href: ROUTES.procurementRun(runId),
        });
        if (result.ok) {
            for (const id of new Set(decision?.lines.map((l) => l.seller_id))) {
                await notify(id, {
                    tone: "info",
                    title: "New order received",
                    body: `${result.state.buyerName} placed an order through procurement.`,
                    href: ROUTES.seller,
                });
            }
        }
    });
    return {
        run_id: runId,
        status: run.status,
        list_filename: list.filename,
        item_count: list.lines.length,
    };
}

export async function recoverInterrupted() {
    const count = await procurement.failRunning(
        "Interrupted by a server restart.",
    );
    if (count)
        console.warn(
            `[procurement] marked ${count} interrupted run(s) as failed`,
        );
}

const runItem = (r: ProcurementRunDoc): ProcurementRunListItem => ({
    id: String(r._id),
    status: r.status,
    list_filename: r.listFilename,
    item_count: r.lines.length,
    total: r.decision?.total ?? null,
    savings: r.decision?.savings ?? null,
    created_at: new Date(r.createdAt).toISOString(),
});

export async function listRuns(userId: string) {
    return (await procurement.runsForBuyer(userId)).map(runItem);
}

export async function getRun(
    userId: string,
    runId: string,
): Promise<ProcurementRunView> {
    const run = await procurement.getRunForBuyer(userId, runId);
    if (!run)
        throw new HttpError(
            404,
            "not_found",
            "That procurement run doesn't exist.",
        );
    const [threads, runOrders, events] = await Promise.all([
        procurement.threadsForRun(runId),
        orders.byIds(run.orderIds.map(String)),
        procurement.eventsForRun(runId),
    ]);
    return {
        id: String(run._id),
        status: run.status,
        list_id: String(run.listId),
        list_filename: run.listFilename,
        lines: run.lines.map(({ item, quantity, unit, notes }) => ({
            item,
            quantity,
            unit,
            notes,
        })),
        seller_count: run.sellerIds.length,
        threads: threads.map((t) => ({
            id: String(t._id),
            seller_name: t.sellerName,
            status: t.status,
            quoted_items: t.quote.length,
            message_count: t.messages.length,
        })),
        decision: run.decision,
        orders: runOrders.map((o) => toOrder(o, userId)),
        error: run.error,
        created_at: new Date(run.createdAt).toISOString(),
        finished_at: run.finishedAt
            ? new Date(run.finishedAt).toISOString()
            : undefined,
        events: events.map(toProcurementEvent),
    };
}

export async function latestRunSummary(userId: string, runId?: string) {
    const run = runId
        ? await procurement.getRunForBuyer(userId, runId)
        : (await procurement.runsForBuyer(userId, 1))[0];
    if (!run) return null;
    const view = await getRun(userId, String(run._id));
    return {
        run_id: view.id,
        status: view.status,
        list: view.list_filename,
        sellers: view.threads.map((t) => ({
            seller: t.seller_name,
            status: t.status,
            quoted_items: t.quoted_items,
        })),
        total: view.decision?.total ?? null,
        savings: view.decision?.savings ?? null,
        rationale: view.decision?.rationale ?? null,
        unfilled: view.decision?.unfilled ?? [],
        orders: view.orders.map((o) => ({
            seller: o.seller_name,
            total: o.total,
            status: o.status,
        })),
        link: ROUTES.procurementRun(view.id),
    };
}

export async function getThread(userId: string, threadId: string) {
    const thread = await procurement.getThread(threadId);
    if (
        !thread ||
        (String(thread.buyerId) !== userId &&
            String(thread.sellerId) !== userId)
    ) {
        throw new HttpError(
            404,
            "not_found",
            "That conversation doesn't exist.",
        );
    }
    const events = await procurement.eventsForRun(String(thread.runId), [
        threadId,
    ]);
    return {
        thread: toThread(thread, userId),
        events: events.map(toProcurementEvent),
    };
}

export async function sellerThreads(userId: string) {
    return (await procurement.threadsForSeller(userId)).map((t) =>
        toThread(t, userId),
    );
}

export async function buyerOrders(userId: string) {
    return (await orders.forBuyer(userId)).map((o) => toOrder(o, userId));
}

export async function sellerOrders(userId: string) {
    return (await orders.forSeller(userId)).map((o) => toOrder(o, userId));
}

export async function orderAction(
    userId: string,
    orderId: string,
    action: OrderAction,
) {
    const order = await orders.getForUser(userId, orderId);
    if (!order || String(order.sellerId) !== userId)
        throw new HttpError(404, "not_found", "That order doesn't exist.");
    const rule = TRANSITIONS[action];
    if (!rule.from.includes(order.status)) {
        throw new HttpError(
            409,
            "conflict",
            `This order is ${order.status} and can't be changed that way.`,
        );
    }
    const updated = await orders.setStatus(orderId, rule.from, rule.to);
    if (!updated)
        throw new HttpError(
            409,
            "conflict",
            "The order changed meanwhile. Refresh and try again.",
        );
    for (const line of order.lines) {
        if (action === "ship")
            await catalogs.ship(line.catalog_item_id, line.quantity);
        if (action === "reject")
            await catalogs.release(line.catalog_item_id, line.quantity);
    }
    if (order.runId) {
        const saved = await procurement.insertEvent({
            runId: String(order.runId),
            type: "order_status",
            data: {
                order_id: orderId,
                seller: order.sellerName,
                status: rule.to,
            },
        });
        if (saved) {
            publishLive(saved.buyerId, {
                type: "procurement_event",
                runId: String(order.runId),
                event: toProcurementEvent(saved.event),
            });
        }
    }
    await notify(String(order.buyerId), {
        tone: action === "reject" ? "warning" : "success",
        title: `Order ${rule.to}`,
        body: `${order.sellerName} ${rule.to} your order (total ${order.total}).`,
        href: order.runId
            ? ROUTES.procurementRun(String(order.runId))
            : ROUTES.procurement,
    });
    return toOrder(updated, userId);
}
