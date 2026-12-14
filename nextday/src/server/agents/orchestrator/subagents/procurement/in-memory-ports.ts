import "server-only";
import { readFile } from "node:fs/promises";
import { basename } from "node:path";
import type {
    NewOrder,
    NewThread,
    ProcurementPorts,
    RunUpdate,
} from "@procurement/ports";
import { parseCatalog } from "@server/utils/marketplace-parse";
import type {
    ProcurementEventType,
    QuoteLine,
    ThreadMessage,
    ThreadStatus,
} from "@/lib/procurement";

export interface MemoryCatalogItem {
    id: string;
    product: string;
    unit?: string;
    price: number;
    stock: number;
    reserved: number;
}

export interface MemorySeller {
    id: string;
    name: string;
    items: MemoryCatalogItem[];
}

export interface MemoryEvent {
    seq: number;
    at: string;
    type: ProcurementEventType;
    threadId?: string;
    data: Record<string, unknown>;
}

export interface MemoryThread extends NewThread {
    id: string;
    status: ThreadStatus;
    messages: ThreadMessage[];
    quote: QuoteLine[];
}

export class InMemoryProcurementPorts implements ProcurementPorts {
    readonly names = new Map<string, string>();
    readonly sellers = new Map<string, MemorySeller>();
    readonly threads = new Map<string, MemoryThread>();
    readonly orders: (NewOrder & { id: string })[] = [];
    readonly runs = new Map<string, RunUpdate>();
    readonly events: MemoryEvent[] = [];
    private counter = 0;

    constructor(private readonly onEvent?: (event: MemoryEvent) => void) {}

    private nextId(prefix: string) {
        this.counter += 1;
        return `${prefix}_${this.counter}`;
    }

    addUser(id: string, name: string) {
        this.names.set(id, name);
        return this;
    }

    addSeller(
        name: string,
        items: Omit<MemoryCatalogItem, "id" | "reserved">[],
    ) {
        const id = this.nextId("seller");
        this.names.set(id, name);
        this.sellers.set(id, {
            id,
            name,
            items: items.map((item) => ({
                ...item,
                id: this.nextId("item"),
                reserved: 0,
            })),
        });
        return id;
    }

    async addSellerCsv(path: string, name?: string) {
        const { rows } = parseCatalog(
            basename(path),
            await readFile(path, "utf8"),
        );
        return this.addSeller(
            name ?? basename(path, ".csv"),
            rows.map(({ product, unit, price, stock }) => ({
                product,
                unit,
                price,
                stock,
            })),
        );
    }

    async displayName(userId: string) {
        return this.names.get(userId) ?? userId;
    }

    async sellersWithStock(excludeUserId: string, limit: number) {
        return [...this.sellers.values()]
            .filter(
                (s) =>
                    s.id !== excludeUserId &&
                    s.items.some((i) => i.stock - i.reserved > 0),
            )
            .slice(0, limit)
            .map((s) => s.id);
    }

    async availableCatalog(sellerId: string) {
        return (this.sellers.get(sellerId)?.items ?? [])
            .filter((i) => i.stock - i.reserved > 0)
            .map((i) => ({
                catalog_item_id: i.id,
                product: i.product,
                unit: i.unit,
                price: i.price,
                available: i.stock - i.reserved,
            }));
    }

    async reserve(catalogItemId: string, quantity: number) {
        for (const seller of this.sellers.values()) {
            const item = seller.items.find((i) => i.id === catalogItemId);
            if (!item) continue;
            if (item.stock - item.reserved < quantity) return false;
            item.reserved += quantity;
            return true;
        }
        return false;
    }

    async createThread(thread: NewThread) {
        const id = this.nextId("thread");
        this.threads.set(id, {
            ...thread,
            id,
            status: "open",
            messages: [],
            quote: [],
        });
        return id;
    }

    async addMessage(threadId: string, message: ThreadMessage) {
        this.threads.get(threadId)?.messages.push(message);
    }

    async updateThread(
        threadId: string,
        fields: { status?: ThreadStatus; quote?: QuoteLine[] },
    ) {
        const thread = this.threads.get(threadId);
        if (thread) Object.assign(thread, fields);
    }

    async createOrder(order: NewOrder) {
        const id = this.nextId("order");
        this.orders.push({ ...order, id });
        return id;
    }

    async updateRun(runId: string, fields: RunUpdate) {
        this.runs.set(runId, { ...this.runs.get(runId), ...fields });
    }

    async publish(
        _runId: string,
        type: ProcurementEventType,
        data: Record<string, unknown> = {},
        thread?: { id: string; sellerId: string },
    ) {
        const event: MemoryEvent = {
            seq: this.events.length + 1,
            at: new Date().toISOString(),
            type,
            threadId: thread?.id,
            data,
        };
        this.events.push(event);
        this.onEvent?.(event);
    }
}
