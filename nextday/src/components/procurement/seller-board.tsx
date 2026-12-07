"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api-client";
import { cn } from "@/lib/cn";
import { formatMoney, formatQty, formatRelative } from "@/lib/format";
import type {
    CatalogSummary,
    CatalogUploadResult,
    NegotiationThreadView,
    OrderView,
} from "@/lib/procurement";
import { ROUTES } from "@/lib/routes";
import { useLive } from "@/lib/use-live";
import { OrdersList } from "./orders-list";
import { ThreadStatusBadge } from "./status-badges";
import { UploadButton } from "./upload-button";

const TABS = [
    { id: "catalog", label: "Catalog" },
    { id: "orders", label: "Orders" },
    { id: "conversations", label: "Agent conversations" },
] as const;
type Tab = (typeof TABS)[number]["id"];

function CatalogTab({
    catalog,
    onCatalog,
}: {
    catalog: CatalogSummary;
    onCatalog: (c: CatalogSummary) => void;
}) {
    const [warnings, setWarnings] = useState<string[]>([]);
    return (
        <Card strong className="space-y-4 p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                    <h2 className="text-base font-semibold text-ink">
                        {catalog.seller_name}
                    </h2>
                    <p className="text-sm text-muted">
                        {catalog.item_count} product(s)
                        {catalog.updated_at
                            ? ` · updated ${formatRelative(catalog.updated_at)}`
                            : ""}
                        . Buyer agents quote from this list at these prices.
                    </p>
                </div>
                <UploadButton<CatalogUploadResult>
                    path="/api/seller/catalog"
                    label={
                        catalog.item_count
                            ? "Replace catalog"
                            : "Upload catalog"
                    }
                    onUploaded={(result) => {
                        onCatalog(result.catalog);
                        setWarnings(result.warnings);
                        toast.success(
                            `Catalog saved: ${result.added} added, ${result.updated} updated, ${result.removed} removed`,
                        );
                    }}
                />
            </div>
            {warnings.length ? (
                <ul className="rounded-2xl bg-accent-soft px-4 py-3 text-xs text-accent-ink">
                    {warnings.map((w) => (
                        <li key={w}>{w}</li>
                    ))}
                </ul>
            ) : null}
            {catalog.items.length ? (
                <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                        <thead className="text-xs text-faint">
                            <tr>
                                <th className="py-2 pr-3 font-medium">
                                    Product
                                </th>
                                <th className="py-2 pr-3 font-medium">Unit</th>
                                <th className="py-2 pr-3 text-right font-medium">
                                    Price
                                </th>
                                <th className="py-2 pr-3 text-right font-medium">
                                    Stock
                                </th>
                                <th className="py-2 pr-3 text-right font-medium">
                                    Reserved
                                </th>
                                <th className="py-2 text-right font-medium">
                                    Available
                                </th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-line">
                            {catalog.items.map((i) => (
                                <tr key={i.id}>
                                    <td className="py-2 pr-3 text-ink">
                                        {i.product}
                                    </td>
                                    <td className="py-2 pr-3 text-muted">
                                        {i.unit ?? "—"}
                                    </td>
                                    <td className="py-2 pr-3 text-right tabular-nums">
                                        {formatMoney(i.price)}
                                    </td>
                                    <td className="py-2 pr-3 text-right tabular-nums">
                                        {formatQty(i.stock)}
                                    </td>
                                    <td className="py-2 pr-3 text-right tabular-nums text-muted">
                                        {formatQty(i.reserved)}
                                    </td>
                                    <td className="py-2 text-right tabular-nums text-ink">
                                        {formatQty(i.available)}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            ) : (
                <p className="text-sm text-muted">
                    Upload a CSV with product, unit, price and stock columns to
                    start selling.
                </p>
            )}
        </Card>
    );
}

function ConversationsTab({ threads }: { threads: NegotiationThreadView[] }) {
    if (!threads.length) {
        return (
            <p className="py-6 text-center text-sm text-muted">
                Conversations with buyer agents appear here.
            </p>
        );
    }
    return (
        <Card strong className="divide-y divide-line">
            {threads.map((t) => (
                <Link
                    key={t.id}
                    href={ROUTES.thread(t.id)}
                    className="flex items-center justify-between gap-3 px-4 py-3 transition-colors hover:bg-white/70"
                >
                    <span>
                        <span className="block text-sm font-medium text-ink">
                            {t.buyer_name}
                        </span>
                        <span className="block text-xs text-muted">
                            {t.messages.length} message(s) · {t.quote.length}{" "}
                            item(s) quoted · {formatRelative(t.created_at)}
                        </span>
                    </span>
                    <ThreadStatusBadge status={t.status} />
                </Link>
            ))}
        </Card>
    );
}

export function SellerBoard({
    initialCatalog,
    initialOrders,
    initialThreads,
}: {
    initialCatalog: CatalogSummary;
    initialOrders: OrderView[];
    initialThreads: NegotiationThreadView[];
}) {
    const [tab, setTab] = useState<Tab>("catalog");
    const [catalog, setCatalog] = useState(initialCatalog);
    const [orders, setOrders] = useState(initialOrders);
    const [threads, setThreads] = useState(initialThreads);

    useLive(async (event) => {
        if (
            event.type === "notification" &&
            event.notification.title === "New order received"
        ) {
            try {
                const [o, c] = await Promise.all([
                    api<{ orders: OrderView[] }>("/api/seller/orders"),
                    api<CatalogSummary>("/api/seller/catalog"),
                ]);
                setOrders(o.orders);
                setCatalog(c);
            } catch {}
        }
        if (
            event.type === "procurement_event" &&
            ["subagent_spawned", "thread_closed"].includes(event.event.type)
        ) {
            try {
                setThreads(
                    (
                        await api<{ threads: NegotiationThreadView[] }>(
                            "/api/seller/threads",
                        )
                    ).threads,
                );
            } catch {}
        }
    });

    const onOrder = async (order: OrderView) => {
        setOrders((current) =>
            current.map((o) => (o.id === order.id ? order : o)),
        );
        try {
            setCatalog(await api<CatalogSummary>("/api/seller/catalog"));
        } catch {}
    };

    return (
        <div className="space-y-4">
            <div
                role="tablist"
                className="inline-flex gap-1 rounded-2xl bg-white/60 p-1"
            >
                {TABS.map((t) => (
                    <button
                        key={t.id}
                        type="button"
                        role="tab"
                        aria-selected={tab === t.id}
                        onClick={() => setTab(t.id)}
                        className={cn(
                            "rounded-xl px-3.5 py-1.5 text-sm transition-colors",
                            tab === t.id
                                ? "bg-primary text-gold"
                                : "text-ink-soft hover:bg-white",
                        )}
                    >
                        {t.label}
                        {t.id === "orders" &&
                        orders.some((o) => o.status === "placed") ? (
                            <span className="ml-1.5 inline-block size-1.5 rounded-full bg-accent align-middle" />
                        ) : null}
                    </button>
                ))}
            </div>
            {tab === "catalog" ? (
                <CatalogTab catalog={catalog} onCatalog={setCatalog} />
            ) : null}
            {tab === "orders" ? (
                <OrdersList
                    orders={orders}
                    onChange={onOrder}
                    empty="Orders from buyers appear here."
                />
            ) : null}
            {tab === "conversations" ? (
                <ConversationsTab threads={threads} />
            ) : null}
        </div>
    );
}
