import type {
    Decision,
    ProcurementEventType,
    ProcurementEventView,
    QuoteLine,
    RunStatus,
    ThreadMessage,
    ThreadStatus,
} from "@/lib/procurement";

export interface LiveThread {
    id: string;
    seller: string;
    status: ThreadStatus;
    messages: ThreadMessage[];
    quote: QuoteLine[];
}

export interface LiveRun {
    status: RunStatus;
    sellers: string[];
    threads: Record<string, LiveThread>;
    decision: Decision | null;
    events: ProcurementEventView[];
}

export const EVENT_LABELS: Record<
    ProcurementEventType,
    (data: Record<string, unknown>) => string
> = {
    run_started: (d) => `Procurement started for ${d.items} item(s)`,
    sellers_found: (d) => {
        const sellers = (d.sellers as string[]) ?? [];
        return sellers.length
            ? `Found ${sellers.length} seller(s): ${sellers.join(", ")}`
            : "No sellers with stock found";
    },
    subagent_spawned: (d) => `Buyer agent started talking to ${d.seller}`,
    message: (d) =>
        d.speaker === "buyer_agent"
            ? `Buyer agent → ${d.seller}`
            : d.speaker === "seller_agent"
              ? `${d.seller} replied`
              : `Note on ${d.seller}`,
    quote: (d) =>
        `${d.seller} quoted ${((d.lines as unknown[]) ?? []).length} item(s)`,
    thread_closed: (d) =>
        d.status === "quoted"
            ? `Finished with ${d.seller}: ${d.quoted_items} item(s) quoted`
            : d.status === "no_match"
              ? `${d.seller} had nothing on the list`
              : `Couldn't finish with ${d.seller}`,
    decision: () => "Compared every quote and chose the cheapest mix",
    order_placed: (d) => `Order placed with ${d.seller}`,
    order_status: (d) => `${d.seller} ${d.status} the order`,
    run_completed: (d) => `Done: ${d.orders} order(s) placed`,
    run_failed: () => "The run stopped because of a server error",
};

export const initialRun = (status: RunStatus): LiveRun => ({
    status,
    sellers: [],
    threads: {},
    decision: null,
    events: [],
});

export function applyEvent(run: LiveRun, event: ProcurementEventView): LiveRun {
    if (run.events.some((e) => e.seq === event.seq)) return run;
    const next: LiveRun = {
        ...run,
        events: [...run.events, event].sort((a, b) => a.seq - b.seq),
        threads: { ...run.threads },
    };
    const d = event.data;
    const thread = event.thread_id
        ? (next.threads[event.thread_id] ?? {
              id: event.thread_id,
              seller: String(d.seller ?? "Seller"),
              status: "open" as ThreadStatus,
              messages: [],
              quote: [],
          })
        : null;

    switch (event.type) {
        case "sellers_found":
            next.sellers = (d.sellers as string[]) ?? [];
            break;
        case "message":
            if (thread) {
                thread.messages = [
                    ...thread.messages,
                    {
                        at: event.at,
                        speaker: d.speaker as ThreadMessage["speaker"],
                        content: String(d.content ?? ""),
                    },
                ];
            }
            break;
        case "quote":
            if (thread) thread.quote = (d.lines as QuoteLine[]) ?? [];
            break;
        case "thread_closed":
            if (thread) thread.status = d.status as ThreadStatus;
            break;
        case "decision":
            next.decision = d as unknown as Decision;
            break;
        case "run_completed":
            next.status = "completed";
            break;
        case "run_failed":
            next.status = "failed";
            break;
    }
    if (thread && event.thread_id)
        next.threads[event.thread_id] = { ...thread };
    return next;
}

export const replay = (status: RunStatus, events: ProcurementEventView[]) =>
    events.reduce(applyEvent, initialRun(status));
