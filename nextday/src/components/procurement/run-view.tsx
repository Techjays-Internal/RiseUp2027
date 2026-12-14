"use client";

import { ArrowLeft, ExternalLink } from "lucide-react";
import Link from "next/link";
import { useCallback, useState } from "react";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import { formatQty, formatRelative } from "@/lib/format";
import type { ProcurementRunView } from "@/lib/procurement";
import { ROUTES } from "@/lib/routes";
import { useLive } from "@/lib/use-live";
import { ActivityLog } from "./activity-log";
import { DecisionPanel } from "./decision-panel";
import { OrdersList } from "./orders-list";
import { QuoteTable } from "./quote-table";
import { applyEvent, replay } from "./run-state";
import { RunStatusBadge, ThreadStatusBadge } from "./status-badges";
import { ThreadMessages } from "./thread-messages";

const REFRESH_ON = new Set([
    "order_placed",
    "order_status",
    "run_completed",
    "run_failed",
]);

export function RunView({ initialRun }: { initialRun: ProcurementRunView }) {
    const [run, setRun] = useState(initialRun);
    const [live, setLive] = useState(() =>
        replay(initialRun.status, initialRun.events),
    );

    const refresh = useCallback(async () => {
        try {
            const { run: fresh } = await api<{ run: ProcurementRunView }>(
                `/api/procurement/runs/${initialRun.id}`,
            );
            setRun(fresh);
            setLive(replay(fresh.status, fresh.events));
        } catch {}
    }, [initialRun.id]);

    useLive((event) => {
        if (event.type !== "procurement_event" || event.runId !== initialRun.id)
            return;
        setLive((current) => applyEvent(current, event.event));
        if (REFRESH_ON.has(event.event.type)) void refresh();
    });

    const threads = Object.values(live.threads);
    const decision = live.decision ?? run.decision;
    const running = live.status === "running";

    return (
        <div className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                    <Link
                        href={ROUTES.procurement}
                        className="inline-flex items-center gap-1 text-xs text-muted hover:text-ink"
                    >
                        <ArrowLeft className="size-3.5" aria-hidden />
                        Procurement
                    </Link>
                    <h1 className="mt-1 text-xl font-semibold text-ink">
                        {run.list_filename}
                    </h1>
                    <p className="text-xs text-muted">
                        {run.lines.length} item(s) · started{" "}
                        {formatRelative(run.created_at)}
                    </p>
                </div>
                <RunStatusBadge status={live.status} />
            </div>

            {run.error && live.status === "failed" ? (
                <Card
                    strong
                    className="border border-accent/30 px-4 py-3 text-sm text-accent-ink"
                >
                    {run.error}
                </Card>
            ) : null}

            <Card strong className="p-5">
                <h2 className="mb-3 text-base font-semibold text-ink">
                    Purchase list
                </h2>
                <ul className="flex flex-wrap gap-2">
                    {run.lines.map((l) => (
                        <li
                            key={l.item}
                            className="rounded-lg bg-surface-muted px-2.5 py-1 text-xs text-ink-soft"
                        >
                            {l.item} · {formatQty(l.quantity, l.unit)}
                        </li>
                    ))}
                </ul>
            </Card>

            <section className="space-y-3">
                <h2 className="text-base font-semibold text-ink">
                    Seller conversations{" "}
                    {live.sellers.length ? `(${live.sellers.length})` : ""}
                </h2>
                {threads.length ? (
                    <div className="grid gap-4 lg:grid-cols-2">
                        {threads.map((t) => (
                            <Card
                                key={t.id}
                                strong
                                className="flex flex-col gap-3 p-4"
                            >
                                <div className="flex items-center justify-between gap-2">
                                    <p className="text-sm font-semibold text-ink">
                                        {t.seller}
                                    </p>
                                    <div className="flex items-center gap-2">
                                        <ThreadStatusBadge status={t.status} />
                                        <Link
                                            href={ROUTES.thread(t.id)}
                                            className="text-muted hover:text-primary"
                                            title="Open conversation"
                                        >
                                            <ExternalLink
                                                className="size-4"
                                                aria-hidden
                                            />
                                            <span className="sr-only">
                                                Open conversation with{" "}
                                                {t.seller}
                                            </span>
                                        </Link>
                                    </div>
                                </div>
                                <div className="max-h-72 overflow-y-auto pr-1">
                                    <ThreadMessages
                                        messages={t.messages}
                                        sellerName={t.seller}
                                    />
                                </div>
                                <QuoteTable lines={t.quote} />
                            </Card>
                        ))}
                    </div>
                ) : (
                    <p className="text-sm text-muted">
                        {running
                            ? "Looking for sellers with stock…"
                            : "No seller was contacted."}
                    </p>
                )}
            </section>

            {decision ? <DecisionPanel decision={decision} /> : null}

            {run.orders.length ? (
                <section className="space-y-3">
                    <h2 className="text-base font-semibold text-ink">
                        Orders placed
                    </h2>
                    <OrdersList orders={run.orders} empty="" />
                </section>
            ) : null}

            <ActivityLog events={live.events} live={running} />
        </div>
    );
}
