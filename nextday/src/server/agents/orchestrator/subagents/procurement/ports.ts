import "server-only";
import type {
    Decision,
    OrderLine,
    ProcurementEventType,
    PurchaseLine,
    QuoteLine,
    RunStatus,
    ThreadMessage,
    ThreadStatus,
} from "@/lib/procurement";

export interface SellerRef {
    id: string;
    name: string;
}

export interface CatalogEntry {
    catalog_item_id: string;
    product: string;
    unit?: string;
    price: number;
    available: number;
}

export interface NewThread {
    runId: string;
    buyerId: string;
    sellerId: string;
    buyerName: string;
    sellerName: string;
}

export interface NewOrder {
    runId: string;
    buyerId: string;
    sellerId: string;
    buyerName: string;
    sellerName: string;
    lines: OrderLine[];
    total: number;
}

export interface RunUpdate {
    status?: RunStatus;
    sellerIds?: string[];
    decision?: Decision | null;
    orderIds?: string[];
    error?: string;
    finishedAt?: Date;
}

export interface ProcurementPorts {
    displayName(userId: string): Promise<string>;
    sellersWithStock(excludeUserId: string, limit: number): Promise<string[]>;
    availableCatalog(sellerId: string): Promise<CatalogEntry[]>;
    reserve(catalogItemId: string, quantity: number): Promise<boolean>;
    createThread(thread: NewThread): Promise<string>;
    addMessage(threadId: string, message: ThreadMessage): Promise<void>;
    updateThread(
        threadId: string,
        fields: { status?: ThreadStatus; quote?: QuoteLine[] },
    ): Promise<void>;
    createOrder(order: NewOrder): Promise<string>;
    updateRun(runId: string, fields: RunUpdate): Promise<void>;
    publish(
        runId: string,
        type: ProcurementEventType,
        data?: Record<string, unknown>,
        thread?: { id: string; sellerId: string },
    ): Promise<void>;
}

export interface ProcurementRunInput {
    runId: string;
    buyerId: string;
    lines: PurchaseLine[];
}
