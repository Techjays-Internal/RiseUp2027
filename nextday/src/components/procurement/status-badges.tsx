import { Badge, type BadgeTone } from "@/components/ui/badge";
import type { OrderStatus, RunStatus, ThreadStatus } from "@/lib/procurement";

const RUN: Record<RunStatus, { label: string; tone: BadgeTone }> = {
    running: { label: "Running", tone: "primary" },
    completed: { label: "Completed", tone: "success" },
    failed: { label: "Failed", tone: "accent" },
};

const THREAD: Record<ThreadStatus, { label: string; tone: BadgeTone }> = {
    open: { label: "Negotiating", tone: "primary" },
    quoted: { label: "Quoted", tone: "success" },
    no_match: { label: "No match", tone: "neutral" },
    failed: { label: "Failed", tone: "accent" },
};

const ORDER: Record<OrderStatus, { label: string; tone: BadgeTone }> = {
    placed: { label: "Placed", tone: "primary" },
    confirmed: { label: "Confirmed", tone: "success" },
    shipped: { label: "Shipped", tone: "accent" },
    rejected: { label: "Rejected", tone: "neutral" },
};

export const RunStatusBadge = ({ status }: { status: RunStatus }) => (
    <Badge tone={RUN[status].tone}>{RUN[status].label}</Badge>
);

export const ThreadStatusBadge = ({ status }: { status: ThreadStatus }) => (
    <Badge tone={THREAD[status].tone}>{THREAD[status].label}</Badge>
);

export const OrderStatusBadge = ({ status }: { status: OrderStatus }) => (
    <Badge tone={ORDER[status].tone}>{ORDER[status].label}</Badge>
);
