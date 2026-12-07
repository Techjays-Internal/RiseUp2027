import "server-only";
import type { CatalogItemDoc } from "@server/models/catalog-item.model";
import type { NegotiationThreadDoc } from "@server/models/negotiation-thread.model";
import type { OrderDoc } from "@server/models/order.model";
import type { ProcurementEventDoc } from "@server/models/procurement-event.model";
import type { PurchaseListDoc } from "@server/models/purchase-list.model";
import type {
    CatalogItemView,
    NegotiationThreadView,
    OrderView,
    ProcurementEventView,
    PurchaseListView,
} from "@/lib/procurement";

const iso = (d: Date | string) => new Date(d).toISOString();
const roleFor = (sellerId: unknown, viewerId: string) =>
    String(sellerId) === viewerId ? "seller" : "buyer";

export const toCatalogItem = (i: CatalogItemDoc): CatalogItemView => ({
    id: String(i._id),
    product: i.product,
    unit: i.unit,
    price: i.price,
    stock: i.stock,
    reserved: i.reserved,
    available: Math.round((i.stock - i.reserved) * 1000) / 1000,
    updated_at: iso(i.updatedAt),
});

export const toPurchaseList = (d: PurchaseListDoc): PurchaseListView => ({
    id: String(d._id),
    filename: d.filename,
    lines: d.lines.map(({ item, quantity, unit, notes }) => ({
        item,
        quantity,
        unit,
        notes,
    })),
    warnings: d.warnings,
    created_at: iso(d.createdAt),
});

export const toOrder = (o: OrderDoc, viewerId: string): OrderView => ({
    id: String(o._id),
    run_id: o.runId ? String(o.runId) : undefined,
    buyer_name: o.buyerName,
    seller_name: o.sellerName,
    lines: o.lines,
    total: o.total,
    status: o.status,
    created_at: iso(o.createdAt),
    updated_at: iso(o.updatedAt),
    viewer_role: roleFor(o.sellerId, viewerId),
});

export const toThread = (
    t: NegotiationThreadDoc,
    viewerId: string,
): NegotiationThreadView => ({
    id: String(t._id),
    run_id: String(t.runId),
    buyer_name: t.buyerName,
    seller_name: t.sellerName,
    status: t.status,
    messages: t.messages,
    quote: t.quote,
    created_at: iso(t.createdAt),
    updated_at: iso(t.updatedAt),
    viewer_role: roleFor(t.sellerId, viewerId),
});

export const toProcurementEvent = (
    e: ProcurementEventDoc,
): ProcurementEventView => ({
    seq: e.seq,
    at: iso(e.at),
    type: e.type,
    thread_id: e.threadId ? String(e.threadId) : undefined,
    data: e.data ?? {},
});
