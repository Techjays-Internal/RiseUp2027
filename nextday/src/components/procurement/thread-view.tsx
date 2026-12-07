"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Card } from "@/components/ui/card";
import type {
    NegotiationThreadView,
    ProcurementEventView,
} from "@/lib/procurement";
import { ROUTES } from "@/lib/routes";
import { useLive } from "@/lib/use-live";
import { QuoteTable } from "./quote-table";
import { applyEvent, replay } from "./run-state";
import { ThreadStatusBadge } from "./status-badges";
import { ThreadMessages } from "./thread-messages";

export function ThreadView({
    thread,
    events,
}: {
    thread: NegotiationThreadView;
    events: ProcurementEventView[];
}) {
    const [live, setLive] = useState(() => replay("running", events));
    useLive((event) => {
        if (event.type !== "procurement_event" || event.runId !== thread.run_id)
            return;
        if (event.event.thread_id && event.event.thread_id !== thread.id)
            return;
        setLive((current) => applyEvent(current, event.event));
    });
    const current = live.threads[thread.id];
    const messages = current?.messages.length
        ? current.messages
        : thread.messages;
    const quote = current?.quote.length ? current.quote : thread.quote;
    const status =
        current && current.status !== "open" ? current.status : thread.status;
    const isSeller = thread.viewer_role === "seller";

    return (
        <div className="space-y-4">
            <Link
                href={
                    isSeller
                        ? ROUTES.seller
                        : ROUTES.procurementRun(thread.run_id)
                }
                className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink"
            >
                <ArrowLeft className="size-3.5" aria-hidden />
                {isSeller ? "Seller" : "Procurement run"}
            </Link>
            <Card strong className="space-y-4 p-5">
                <div className="flex items-center justify-between gap-3">
                    <div>
                        <h1 className="text-lg font-semibold text-ink">
                            {thread.buyer_name} ↔ {thread.seller_name}
                        </h1>
                        <p className="text-xs text-muted">
                            {isSeller
                                ? "A buyer's agent asked your sales agent for a quote."
                                : "Your buyer agent negotiating with this seller's agent."}
                        </p>
                    </div>
                    <ThreadStatusBadge status={status} />
                </div>
                <ThreadMessages
                    messages={messages}
                    sellerName={thread.seller_name}
                />
                <div className="border-t border-line pt-3">
                    <h2 className="mb-2 text-sm font-semibold text-ink">
                        Validated quote
                    </h2>
                    <QuoteTable lines={quote} />
                </div>
            </Card>
        </div>
    );
}
