export interface PurchaseLine {
    item: string;
    quantity: number;
    unit?: string;
    notes?: string;
}

export interface QuoteLine {
    request_item: string;
    product: string;
    unit?: string;
    unit_price: number;
    quantity: number;
    catalog_item_id: string;
}

export interface DecisionAlternative {
    seller_name: string;
    unit_price: number;
    quantity: number;
}

export interface DecisionLine {
    item: string;
    quantity: number;
    seller_id: string;
    seller_name: string;
    product: string;
    catalog_item_id: string;
    unit?: string;
    unit_price: number;
    line_total: number;
    alternatives: DecisionAlternative[];
}

export interface UnfilledLine {
    item: string;
    quantity_missing: number;
    reason: string;
}

export interface Decision {
    lines: DecisionLine[];
    unfilled: UnfilledLine[];
    total: number;
    baseline_total: number | null;
    savings: number | null;
    rationale?: string;
}

export interface OrderLine {
    catalog_item_id: string;
    product: string;
    unit?: string;
    quantity: number;
    unit_price: number;
    line_total: number;
}

export const RUN_STATUSES = ["running", "completed", "failed"] as const;
export type RunStatus = (typeof RUN_STATUSES)[number];

export const THREAD_STATUSES = [
    "open",
    "quoted",
    "no_match",
    "failed",
] as const;
export type ThreadStatus = (typeof THREAD_STATUSES)[number];

export const ORDER_STATUSES = [
    "placed",
    "confirmed",
    "shipped",
    "rejected",
] as const;
export type OrderStatus = (typeof ORDER_STATUSES)[number];

export const ORDER_ACTIONS = ["confirm", "ship", "reject"] as const;
export type OrderAction = (typeof ORDER_ACTIONS)[number];

export type Speaker = "buyer_agent" | "seller_agent" | "system";

export interface ThreadMessage {
    at: string;
    speaker: Speaker;
    content: string;
}

export const PROCUREMENT_EVENT_TYPES = [
    "run_started",
    "sellers_found",
    "subagent_spawned",
    "message",
    "quote",
    "thread_closed",
    "decision",
    "order_placed",
    "order_status",
    "run_completed",
    "run_failed",
] as const;
export type ProcurementEventType = (typeof PROCUREMENT_EVENT_TYPES)[number];
export const TERMINAL_EVENTS: ProcurementEventType[] = [
    "run_completed",
    "run_failed",
];

export interface ProcurementEventView {
    seq: number;
    at: string;
    type: ProcurementEventType;
    thread_id?: string;
    data: Record<string, unknown>;
}

export interface CatalogItemView {
    id: string;
    product: string;
    unit?: string;
    price: number;
    stock: number;
    reserved: number;
    available: number;
    updated_at: string;
}

export interface CatalogSummary {
    seller_name: string;
    item_count: number;
    items: CatalogItemView[];
    updated_at: string | null;
}

export interface CatalogUploadResult {
    added: number;
    updated: number;
    removed: number;
    warnings: string[];
    catalog: CatalogSummary;
}

export interface PurchaseListView {
    id: string;
    filename: string;
    lines: PurchaseLine[];
    warnings: string[];
    created_at: string;
}

export interface OrderView {
    id: string;
    run_id?: string;
    buyer_name: string;
    seller_name: string;
    lines: OrderLine[];
    total: number;
    status: OrderStatus;
    created_at: string;
    updated_at: string;
    viewer_role: "buyer" | "seller";
}

export interface NegotiationThreadView {
    id: string;
    run_id: string;
    buyer_name: string;
    seller_name: string;
    status: ThreadStatus;
    messages: ThreadMessage[];
    quote: QuoteLine[];
    created_at: string;
    updated_at: string;
    viewer_role: "buyer" | "seller";
}

export interface RunThreadSummary {
    id: string;
    seller_name: string;
    status: ThreadStatus;
    quoted_items: number;
    message_count: number;
}

export interface ProcurementRunView {
    id: string;
    status: RunStatus;
    list_id: string;
    list_filename: string;
    lines: PurchaseLine[];
    seller_count: number;
    threads: RunThreadSummary[];
    decision: Decision | null;
    orders: OrderView[];
    error?: string;
    created_at: string;
    finished_at?: string;
    events: ProcurementEventView[];
}

export interface ProcurementRunListItem {
    id: string;
    status: RunStatus;
    list_filename: string;
    item_count: number;
    total: number | null;
    savings: number | null;
    created_at: string;
}
